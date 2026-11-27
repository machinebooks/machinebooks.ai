import argparse
import hashlib
import importlib.util
import json
from pathlib import Path

from toolkit import build_database, normalize, query, timeline


def main():
    parser = argparse.ArgumentParser(description='Run only manually reviewed code in an isolated environment.')
    parser.add_argument('--candidate', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise SystemExit('BLOCKED: output already exists')
    source = args.candidate.read_bytes()
    spec = importlib.util.spec_from_file_location('reviewed_candidate', args.candidate)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    root = Path(__file__).parent
    checks = []
    for name in ('events.log', 'heldout.log'):
        text = (root / name).read_text(encoding='utf-8')
        expected = normalize(text)
        try:
            actual = module.normalize(text)
            matched = actual == expected
            checks.append({'fixture': name, 'exact_match': matched,
                           'expected': expected, 'actual': actual})
            if matched:
                connection = build_database(actual['accepted'])
                actor = 'ana' if name == 'events.log' else 'new-user'
                observed = query(connection, actor, 'export_completed')
                reference_connection = build_database(expected['accepted'])
                reference = query(reference_connection, actor, 'export_completed')
                checks[-1]['query_exact_match'] = observed == reference
                checks[-1]['timeline_exact_match'] = timeline(actual['accepted']) == timeline(expected['accepted'])
                connection.close()
                reference_connection.close()
        except Exception as exc:
            checks.append({'fixture': name, 'exact_match': False,
                           'error_type': type(exc).__name__, 'error': str(exc)})
    negative_inputs = [
        'T90|2026-02-30T08:00:00Z|a|read|x',
        'T90|2026-06-04T08:00:00Z|a|read|x\\',
        'T90|2026-06-04T08:00:00Z|a|read',
        'bad|2026-06-04T08:00:00Z|a|read|x',
        'T90|2026-06-04T08:00:00Z||read|x',
        'T\u0669\u0660|2026-06-04T08:00:00Z|a|read|x',
        'T90|2026-06-04T08:00:00+24:00|a|read|x',
        'T90||a|read|x',
    ]
    for index, text in enumerate(negative_inputs, 1):
        try:
            expected, actual = normalize(text), module.normalize(text)
            checks.append({'negative': index, 'exact_match': actual == expected,
                           'expected': expected, 'actual': actual})
        except Exception as exc:
            checks.append({'negative': index, 'exact_match': False,
                           'error_type': type(exc).__name__, 'error': str(exc)})
    passed = sum(check['exact_match'] for check in checks)
    receipt = {'candidate_sha256': hashlib.sha256(source).hexdigest(),
               'checks': checks, 'passed': passed, 'total': len(checks),
               'all_passed': passed == len(checks),
               'scope': 'reviewed parser versus preceding editorial reference; not a security sandbox',
               'approved': False}
    args.output.write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'passed': passed, 'total': len(checks), 'all_passed': receipt['all_passed']}))
    raise SystemExit(0 if receipt['all_passed'] else 1)


if __name__ == '__main__':
    main()
