import argparse
from datetime import datetime, timezone
import json
from pathlib import Path


def parse_utc(value):
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(parsed):
        raise ValueError(f"La fecha debe estar en UTC: {value}")
    return parsed


def audit(payload):
    exceptions = []
    source_gaps = 0
    stale_acks = 0
    for source in payload["sources"]:
        expected = parse_utc(source["expected_end_utc"])
        reconciled = parse_utc(source["reconciled_end_utc"])
        if reconciled < expected:
            source_gaps += 1
            exceptions.append({
                "kind": "source_gap",
                "id": source["id"],
                "expected_end_utc": source["expected_end_utc"],
                "reconciled_end_utc": source["reconciled_end_utc"],
            })

    for case in payload["escalated_cases"]:
        if case["acknowledged_version"] != case["current_version"]:
            stale_acks += 1
            exceptions.append({
                "kind": "ack_missing_or_stale",
                "id": case["id"],
                "current_version": case["current_version"],
                "acknowledged_version": case["acknowledged_version"],
            })

    return {
        "checked_at_utc": payload["checked_at_utc"],
        "source_coverage_confirmed": source_gaps == 0,
        "escalations_acknowledged": stale_acks == 0,
        "exceptions": exceptions,
    }


def main():
    parser = argparse.ArgumentParser(description="Auditoría didáctica de cobertura y acuses")
    parser.add_argument("fixture", type=Path)
    args = parser.parse_args()
    payload = json.loads(args.fixture.read_text(encoding="utf-8"))
    parse_utc(payload["checked_at_utc"])
    print(json.dumps(audit(payload), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
