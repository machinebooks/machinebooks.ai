import argparse
import hashlib
import json
import platform
import re
import sqlite3
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path


FIELDS = ('id', 'time', 'actor', 'action', 'object')
ACTIONS = {'read', 'export_requested', 'export_completed'}
QUERY = '''SELECT id, time, action, object, line
FROM events WHERE actor = ? AND action = ? ORDER BY time, id'''


def split_fields(text):
    fields, current, escaped = [], [], False
    for char in text:
        if escaped:
            if char not in {'|', '\\'}:
                raise ValueError('invalid_escape')
            current.append(char)
            escaped = False
        elif char == '\\':
            escaped = True
        elif char == '|':
            fields.append(''.join(current))
            current = []
        else:
            current.append(char)
    if escaped:
        raise ValueError('trailing_escape')
    return fields + [''.join(current)]


def utc_time(value):
    if not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:Z|[+-][0-9]{2}:[0-9]{2})', value):
        raise ValueError('explicit_timezone_required')
    try:
        stamp = datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError as exc:
        raise ValueError('invalid_time') from exc
    return stamp.astimezone(timezone.utc).isoformat().replace('+00:00', 'Z')


def normalize(text):
    rows, rejected, seen = [], [], set()
    for number, line in enumerate(text.splitlines(), 1):
        try:
            values = split_fields(line)
            if len(values) != len(FIELDS):
                raise ValueError('field_count')
            row = dict(zip(FIELDS, values))
            if not re.fullmatch(r'T[0-9]{2,}', row['id']):
                raise ValueError('invalid_id')
            if row['id'] in seen:
                raise ValueError('duplicate_id')
            if row['action'] not in ACTIONS:
                raise ValueError('unknown_action')
            if not row['actor'] or not row['object']:
                raise ValueError('empty_value')
            row['time'] = utc_time(row['time'])
            row['line'] = number
            rows.append(row)
            seen.add(row['id'])
        except ValueError as exc:
            rejected.append({'line': number, 'reason': str(exc)})
    return {'physical_lines': len(text.splitlines()),
            'accepted': rows, 'rejected': rejected}


def build_database(rows):
    connection = sqlite3.connect(':memory:')
    connection.execute('''CREATE TABLE events
        (id TEXT PRIMARY KEY, time TEXT, actor TEXT,
         action TEXT, object TEXT, line INTEGER)''')
    connection.executemany('INSERT INTO events VALUES (?, ?, ?, ?, ?, ?)',
                           [tuple(row[key] for key in (*FIELDS, 'line')) for row in rows])
    connection.execute('CREATE INDEX by_actor_action_time ON events(actor, action, time, id)')
    return connection


def query(connection, actor, action):
    return [list(row) for row in connection.execute(QUERY, (actor, action))]


def reference_query(rows, actor, action):
    selected = [row for row in rows
                if row['actor'] == actor and row['action'] == action]
    return [[row[key] for key in ('id', 'time', 'action', 'object', 'line')]
            for row in sorted(selected, key=lambda row: (row['time'], row['id']))]


def timeline(rows):
    return [row['id'] for row in sorted(rows, key=lambda row: (row['time'], row['id']))]


def make_corpus(size):
    return [dict(id=f'B{index:08}', time=f'2026-06-04T08:{index % 60:02}:00Z',
                 actor=f'user{index % 100}', action='read' if index % 3 else 'export_requested',
                 object=f'object{index % 17}', line=index + 1)
            for index in range(size)]


def measure(call, repeats):
    durations = []
    for _ in range(repeats):
        start = time.perf_counter_ns()
        call()
        durations.append(time.perf_counter_ns() - start)
    return {'samples_ns': durations, 'median_ns': statistics.median(durations)}


def run_benchmark(size=30000, repeats=7):
    rows = make_corpus(size)
    start = time.perf_counter_ns()
    connection = build_database(rows)
    setup_ns = time.perf_counter_ns() - start
    expected = reference_query(rows, 'user42', 'read')
    actual = query(connection, 'user42', 'read')
    if actual != expected:
        raise ValueError('benchmark_result_mismatch')
    reference_query(rows, 'user42', 'read')
    query(connection, 'user42', 'read')
    scan = measure(lambda: reference_query(rows, 'user42', 'read'), repeats)
    indexed = measure(lambda: query(connection, 'user42', 'read'), repeats)
    plan = [list(row) for row in connection.execute(
        'EXPLAIN QUERY PLAN ' + QUERY, ('user42', 'read'))]
    connection.close()
    return {'python': platform.python_version(), 'sqlite': sqlite3.sqlite_version,
            'platform': platform.platform(), 'rows': size, 'repeats': repeats,
            'rows_returned': len(actual), 'exact_match': True,
            'database_setup_ns': setup_ns, 'python_scan': scan, 'sqlite_indexed': indexed,
            'query_plan': plan, 'scope': 'warm query only; no model or human time measured'}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=['run', 'benchmark'])
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise SystemExit('BLOCKED: output already exists')
    if args.command == 'benchmark':
        receipt = run_benchmark()
    else:
        source = Path(__file__).with_name('events.log')
        raw = source.read_bytes()
        result = normalize(raw.decode('utf-8'))
        connection = build_database(result['accepted'])
        receipt = {'input_sha256': hashlib.sha256(raw).hexdigest(),
                   'input_bytes': len(raw), 'parser': result,
                   'ana_completed': query(connection, 'ana', 'export_completed'),
                   'timeline': timeline(result['accepted']),
                   'model_called': False, 'approved': False}
        connection.close()
    args.output.write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(receipt, indent=2))


if __name__ == '__main__':
    main()
