"""Reproduce a synthetic, read-only hunting campaign."""

import copy
import json
import sys
from datetime import datetime
from pathlib import Path


def instant(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def evaluate(record):
    campaign = record["campaign"]
    start = instant(campaign["start_utc"])
    end = instant(campaign["end_utc"])
    if start >= end:
        raise ValueError("campaign window must end after start")

    events = [event for event in record["events"] if start <= instant(event["time_utc"]) < end]
    coverage = record["coverage"]
    gaps = sorted(source for source in ("identity", "endpoint", "inventory") if coverage[source] != "complete")
    logins = [event for event in events if event["source"] == "identity" and event["kind"] == "service_login"]
    login_assets = {event["asset"] for event in logins}
    tasks = [
        event for event in events
        if event["source"] == "endpoint"
        and event["kind"] == "scheduled_task_created"
        and event["asset"] in login_assets
    ]
    inventory = record["inventory"]
    candidates = []
    for login in logins:
        asset = login["asset"]
        if inventory.get(asset, {}).get("role") != "user_station":
            continue
        for task in tasks:
            elapsed = (instant(task["time_utc"]) - instant(login["time_utc"])).total_seconds()
            if task["account"] == login["account"] and task["asset"] == asset and 0 <= elapsed <= 900:
                candidates.append({
                    "asset": asset,
                    "account": login["account"],
                    "evidence": [login["id"], task["id"]],
                    "state": "review",
                    "alternative": "No se ha descartado una administración autorizada",
                })

    return {
        "campaign_id": campaign["id"],
        "hypothesis": campaign["hypothesis"],
        "window_utc": [campaign["start_utc"], campaign["end_utc"]],
        "query_receipts": [
            {"query": "service_logins", "rows": len(logins)},
            {"query": "tasks_on_login_assets", "rows": len(tasks), "trigger": "service_logins"},
        ],
        "coverage_gaps": gaps,
        "candidates": candidates,
        "result": "candidates_for_review" if candidates else ("inconclusive" if gaps else "no_matches_in_covered_window"),
    }


def self_test(record):
    baseline = evaluate(record)
    assert len(baseline["candidates"]) == 1
    assert baseline["candidates"][0]["state"] == "review"
    assert baseline["coverage_gaps"] == ["inventory"]

    no_task = copy.deepcopy(record)
    no_task["events"] = [event for event in no_task["events"] if event["id"] != "H-02"]
    assert not evaluate(no_task)["candidates"]

    wrong_asset = copy.deepcopy(record)
    next(event for event in wrong_asset["events"] if event["id"] == "H-02")["asset"] = "wk-8"
    assert not evaluate(wrong_asset)["candidates"]

    missing_identity = copy.deepcopy(no_task)
    missing_identity["coverage"]["identity"] = "partial"
    assert evaluate(missing_identity)["result"] == "inconclusive"

    return {"self_test": "passed", "mutations_checked": 3}


def main():
    if len(sys.argv) not in (2, 3) or (len(sys.argv) == 3 and sys.argv[2] != "--self-test"):
        raise SystemExit("usage: python evaluar_hunting.py fixture.json [--self-test]")
    record = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    result = self_test(record) if len(sys.argv) == 3 else evaluate(record)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
