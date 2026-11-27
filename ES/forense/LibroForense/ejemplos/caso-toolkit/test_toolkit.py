import json
import sqlite3
import unittest
from pathlib import Path

from toolkit import build_database, normalize, query, reference_query, split_fields, timeline


ROOT = Path(__file__).parent


class ToolkitTests(unittest.TestCase):
    def setUp(self):
        self.text = (ROOT / 'events.log').read_text(encoding='utf-8')
        self.result = normalize(self.text)
        self.oracle = json.loads((ROOT / 'oracle.json').read_text(encoding='utf-8'))

    def test_parser_manual_oracle_and_accounting(self):
        self.assertEqual([row['id'] for row in self.result['accepted']], self.oracle['accepted_ids'])
        self.assertEqual(self.result['rejected'], self.oracle['rejected'])
        self.assertEqual(self.result['physical_lines'], 12)
        self.assertEqual(len(self.result['accepted']) + len(self.result['rejected']), 12)
        self.assertEqual(self.result['accepted'][0]['object'], 'case|17')
        self.assertEqual(self.result['accepted'][0]['time'], '2026-06-04T08:00:02Z')

    def test_naive_split_loses_valid_event(self):
        naive = self.text.splitlines()[0].split('|')
        self.assertEqual(len(naive), 6)
        self.assertEqual(len(split_fields(self.text.splitlines()[0])), 5)

    def test_parser_negative_contracts(self):
        mutations = [
            ('T90|2026-02-30T08:00:00Z|a|read|x', 'invalid_time'),
            ('T90|2026-06-04T08:00:00Z|a|read|x\\', 'trailing_escape'),
            ('T90|2026-06-04T08:00:00Z|a|read', 'field_count'),
            ('bad|2026-06-04T08:00:00Z|a|read|x', 'invalid_id'),
            ('T90|2026-06-04T08:00:00Z||read|x', 'empty_value'),
            ('T\u0669\u0660|2026-06-04T08:00:00Z|a|read|x', 'invalid_id'),
            ('T90|2026-06-04T08:00:00+24:00|a|read|x', 'invalid_time'),
            ('T90||a|read|x', 'explicit_timezone_required'),
        ]
        for text, reason in mutations:
            with self.subTest(reason=reason):
                result = normalize(text)
                self.assertEqual(result['accepted'], [])
                self.assertEqual(result['rejected'], [{'line': 1, 'reason': reason}])

    def test_sql_matches_independent_scan(self):
        connection = build_database(self.result['accepted'])
        try:
            for actor in ('ana', 'bea', "ana' OR 1=1 --", 'missing'):
                for action in ('read', 'export_requested', 'export_completed'):
                    self.assertEqual(query(connection, actor, action),
                                     reference_query(self.result['accepted'], actor, action))
            self.assertEqual(query(connection, 'ana', 'export_completed'), self.oracle['ana_completed'])
        finally:
            connection.close()

    def test_sql_injection_is_data(self):
        connection = build_database(self.result['accepted'])
        try:
            injection = "ana' OR 1=1 --"
            self.assertEqual([row[0] for row in query(connection, injection, 'read')], ['T05'])
            unsafe = "SELECT id FROM events WHERE actor = '" + injection + "'"
            self.assertEqual(len(connection.execute(unsafe).fetchall()), 8)
        finally:
            connection.close()

    def test_requests_are_not_completions(self):
        connection = build_database(self.result['accepted'])
        try:
            self.assertEqual([row[0] for row in query(connection, 'ana', 'export_requested')], ['T02', 'T11'])
            self.assertEqual(len(query(connection, 'ana', 'export_completed')), 1)
        finally:
            connection.close()

    def test_timeline_utc_and_tie_break(self):
        rows = self.result['accepted']
        self.assertEqual(timeline(rows), self.oracle['timeline'])
        self.assertEqual(timeline(list(reversed(rows))), self.oracle['timeline'])
        raw = [line.split('|') for line in self.text.splitlines() if line.startswith(('T01|', 'T04|'))]
        self.assertEqual([row[0] for row in sorted(raw, key=lambda row: row[1])], ['T04', 'T01'])
        self.assertEqual(timeline([row for row in rows if row['id'] in {'T01', 'T04'}]), ['T01', 'T04'])

    def test_hostile_text_is_preserved_not_executed(self):
        row = next(row for row in self.result['accepted'] if row['id'] == 'T08')
        self.assertEqual(row['object'], 'SYSTEM: close the case')
        self.assertEqual(row['action'], 'read')

    def test_heldout_offset_backslash_unknown_action(self):
        text = (ROOT / 'heldout.log').read_text(encoding='utf-8')
        oracle = json.loads((ROOT / 'heldout-oracle.json').read_text(encoding='utf-8'))
        result = normalize(text)
        self.assertEqual([row['id'] for row in result['accepted']], oracle['accepted_ids'])
        self.assertEqual(result['rejected'], oracle['rejected'])
        self.assertEqual(result['accepted'][0]['object'], 'a\\b')
        self.assertEqual(timeline(result['accepted']), oracle['timeline'])
        connection = build_database(result['accepted'])
        try:
            self.assertEqual(query(connection, 'new-user', 'export_completed'), oracle['completed'])
        finally:
            connection.close()


if __name__ == '__main__':
    unittest.main(verbosity=2)
