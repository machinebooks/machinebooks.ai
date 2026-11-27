"""Check a synthetic paginated ingestion receipt without contacting a source."""

import copy
import json
import sys
from collections import Counter
from pathlib import Path


def evaluate(record):
    pages = record["pages"]
    delivered = [item for page in pages if page["status"] == "ok" for item in page["ids"]]
    counts = Counter(delivered)
    unique_ids = set(delivered)
    missing = sorted(set(record["expected_ids"]) - unique_ids)
    safe_pages = [page for page in pages if page["status"] == "ok" and page["persisted"]]
    safe_cursor = safe_pages[-1]["cursor_out"] if safe_pages else None

    correction = record["correction"]
    late = record["late_event"]
    checks = {
        "gap_visible": bool(missing) and bool(record.get("exception")) and not record["claimed_complete"],
        "cursor_safe": record["committed_cursor"] == safe_cursor,
        "expired_cursor_restarted": not record["cursor_expired"] or record["restart_from_safe_window"],
        "correction_preserved": correction["id"] in unique_ids and correction["old_version"] != correction["new_version"] and correction["old_preserved"],
        "late_event_reviewed": late["event_time_in_window"] and late["published_after_read"] and late["reevaluation_assigned"],
    }
    return {
        "transport_objects": len(delivered),
        "unique_ids": len(unique_ids),
        "repeated_ids": sorted(key for key, value in counts.items() if value > 1),
        "missing_ids": missing,
        "safe_cursor": safe_cursor,
        "checks": checks,
        "passed": all(checks.values()),
    }


def self_test(record):
    baseline = evaluate(record)
    assert baseline["passed"]
    assert baseline["transport_objects"] == 12
    assert baseline["unique_ids"] == 8
    assert len(baseline["missing_ids"]) == 4

    hidden_gap = copy.deepcopy(record)
    hidden_gap["claimed_complete"] = True
    assert not evaluate(hidden_gap)["checks"]["gap_visible"]

    advanced_cursor = copy.deepcopy(record)
    advanced_cursor["committed_cursor"] = "page-3"
    assert not evaluate(advanced_cursor)["checks"]["cursor_safe"]

    no_restart = copy.deepcopy(record)
    no_restart["restart_from_safe_window"] = False
    assert not evaluate(no_restart)["checks"]["expired_cursor_restarted"]

    lost_history = copy.deepcopy(record)
    lost_history["correction"]["old_preserved"] = False
    assert not evaluate(lost_history)["checks"]["correction_preserved"]

    lost_review = copy.deepcopy(record)
    lost_review["late_event"]["reevaluation_assigned"] = False
    assert not evaluate(lost_review)["checks"]["late_event_reviewed"]

    return {"self_test": "passed", "mutations_rejected": 5}


def main():
    if len(sys.argv) not in (2, 3) or (len(sys.argv) == 3 and sys.argv[2] != "--self-test"):
        raise SystemExit("usage: python evaluar_ingesta.py fixture.json [--self-test]")
    record = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    result = self_test(record) if len(sys.argv) == 3 else evaluate(record)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    if len(sys.argv) == 2 and not result["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
