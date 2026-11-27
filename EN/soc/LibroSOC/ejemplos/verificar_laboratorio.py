"""Validate synthetic SOC handoff receipts from a local JSON fixture."""

import copy
import json
import sys
from pathlib import Path


def evaluate(record):
    source = record["source"]
    expected = set(source["expected_pages"])
    received = set(source["received_pages"])
    missing = sorted(expected - received)
    coverage = received <= expected and bool(missing) and bool(source.get("exception"))

    support = record["support"]
    attempts = support["attempts"]
    failed_primary = any(
        item["channel"] == "primary" and item["status"] == "failed"
        for item in attempts
    )
    acknowledged_alternate = any(
        item["channel"] == "alternate"
        and item["status"] == "received"
        and item.get("ack_receipt")
        for item in attempts
    )
    delivery = bool(support.get("report_id")) and failed_primary and acknowledged_alternate

    handoff = record["handoff"]
    accepted = handoff["accepted"]
    accepted_versions = [item["version"] for item in accepted if item.get("receipt")]
    current_acknowledged = handoff["current_version"] in accepted_versions
    prior_preserved = any(version < handoff["current_version"] for version in accepted_versions)
    versions = current_acknowledged and prior_preserved

    action = record["action"]
    requested = action["request_status"] == "accepted" and bool(action.get("request_receipt"))
    effect = action["effect_status"]
    if effect == "verified":
        action_trace = bool(action.get("effect_receipt"))
    elif effect == "pending":
        action_trace = bool(action.get("exception")) and bool(action.get("next_check_utc"))
    else:
        action_trace = False

    checks = {
        "coverage_gap_recorded": coverage,
        "support_received_and_acknowledged": delivery,
        "current_l2_version_acknowledged": versions,
        "action_effect_traced": requested and action_trace,
    }
    return {"checks": checks, "missing_pages": missing, "passed": all(checks.values())}


def self_test(record):
    assert evaluate(record)["passed"]

    no_gap_receipt = copy.deepcopy(record)
    no_gap_receipt["source"]["exception"] = None
    assert not evaluate(no_gap_receipt)["checks"]["coverage_gap_recorded"]

    no_support_ack = copy.deepcopy(record)
    no_support_ack["support"]["attempts"][1]["ack_receipt"] = None
    assert not evaluate(no_support_ack)["checks"]["support_received_and_acknowledged"]

    stale_l2 = copy.deepcopy(record)
    stale_l2["handoff"]["accepted"] = stale_l2["handoff"]["accepted"][:1]
    assert not evaluate(stale_l2)["checks"]["current_l2_version_acknowledged"]

    no_effect_proof = copy.deepcopy(record)
    no_effect_proof["action"]["effect_receipt"] = None
    assert not evaluate(no_effect_proof)["checks"]["action_effect_traced"]

    no_request_proof = copy.deepcopy(record)
    no_request_proof["action"]["request_receipt"] = None
    assert not evaluate(no_request_proof)["checks"]["action_effect_traced"]

    return {"self_test": "passed", "mutations_rejected": 5}


def main():
    if len(sys.argv) not in (2, 3) or (len(sys.argv) == 3 and sys.argv[2] != "--self-test"):
        raise SystemExit("usage: python verificar_laboratorio.py fixture.json [--self-test]")
    record = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    result = self_test(record) if len(sys.argv) == 3 else evaluate(record)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    if len(sys.argv) == 2 and not result["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
