"""Check atomic evidence claims without treating natural-language truth as solved."""
import argparse
import hashlib
import json
from pathlib import Path


def verify(receipt, claims):
    if not isinstance(receipt, dict) or not isinstance(claims, list):
        raise ValueError('Receipt object and claims array required')
    evidence = receipt.get('received_evidence', {})
    if not isinstance(evidence, dict):
        raise ValueError('Evidence must be an object keyed by ID')
    results = []
    for claim in claims:
        result = {'claim': claim, 'supported': False}
        if not isinstance(claim, dict) or set(claim) != {'id', 'path', 'equals'}:
            result['reason'] = 'Invalid claim schema'
        elif not isinstance(claim['id'], str):
            result['reason'] = 'Evidence ID must be a string'
        elif type(claim['equals']) not in (type(None), bool, int, float, str):
            result['reason'] = 'Atomic claims require a scalar JSON value'
        elif claim['id'] not in evidence:
            result['reason'] = 'Evidence was not received'
        elif not isinstance(claim['path'], list) or not claim['path']:
            result['reason'] = 'Nonempty field path required'
        else:
            value = evidence[claim['id']]
            for key in claim['path']:
                if not isinstance(key, str) or not isinstance(value, dict) or key not in value:
                    result['reason'] = 'Missing field is not evidence of absence'
                    break
                value = value[key]
            else:
                result['observed'] = value
                result['supported'] = type(value) is type(claim['equals']) and value == claim['equals']
                result['reason'] = 'Exact typed field comparison'
        results.append(result)
    return {'scope': 'Atomic field equality only; human semantic review still required',
            'passed': sum(item['supported'] for item in results), 'total': len(results),
            'all_supported': bool(results) and all(item['supported'] for item in results),
            'results': results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--receipt', required=True)
    parser.add_argument('--claims', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    receipt_bytes = Path(args.receipt).read_bytes()
    claims_bytes = Path(args.claims).read_bytes()
    receipt = json.loads(receipt_bytes)
    claims = json.loads(claims_bytes)
    if not isinstance(claims, list):
        raise ValueError('Claims must be a JSON array')
    report = verify(receipt, claims)
    report['receipt_file_sha256'] = hashlib.sha256(receipt_bytes).hexdigest()
    report['claims_file_sha256'] = hashlib.sha256(claims_bytes).hexdigest()
    Path(args.output).write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps({'passed': report['passed'], 'total': report['total']}))
    raise SystemExit(0 if report['all_supported'] else 2)


if __name__ == '__main__':
    main()
