import argparse
import copy
import json
from pathlib import Path


def evaluate(data):
    events = {item["id"]: item for item in data["events"]}
    visibility = data["visibility"]
    relations = {item["id"]: item for item in data["relations"]}
    handoff = data["handoff"]
    summary = data["shared_summary"]

    checks = {
        "local_scope": (
            all(events[item]["site"] == "north" for item in visibility["north"])
            and all(events[item]["site"] == "south" for item in visibility["south"])
            and set(visibility["north"]) == {"N-01"}
            and set(visibility["south"]) == {"S-01"}
        ),
        "coordinator_minimized": (
            visibility["coordinator_raw"] == []
            and set(summary) <= set(data["allowed_summary_fields"])
            and "display_name" not in summary
            and "asset_id" not in summary
        ),
        "name_collision_rejected": (
            events["N-01"]["display_name"] == events["S-01"]["display_name"]
            and events["N-01"]["asset_id"] != events["S-01"]["asset_id"]
            and relations["REL-NAME"]["state"] == "rejected"
            and relations["REL-NAME"]["reason"] == "identity_bridge_not_demonstrated"
        ),
        "temporal_relation_provisional": (
            relations["REL-TIME"]["basis"] == "overlapping_windows"
            and relations["REL-TIME"]["state"] == "candidate"
        ),
        "handoff_not_accepted": (
            handoff["sent"]
            and handoff["delivered"]
            and handoff["accepted_version"] < handoff["package_version"]
            and handoff["exception"] == "stale_ack"
            and handoff["owner"] == "coordinator"
        ),
    }
    return {"exercise_id": data["exercise_id"], "checks": checks, "passed": all(checks.values())}


def self_test(data):
    changes = [
        lambda item: item["visibility"]["north"].append("S-01"),
        lambda item: item["visibility"]["coordinator_raw"].append("S-01"),
        lambda item: item["relations"][0].update(state="confirmed"),
        lambda item: item["handoff"].update(exception="none"),
    ]
    for change in changes:
        mutated = copy.deepcopy(data)
        change(mutated)
        if evaluate(mutated)["passed"]:
            return {"mutations_rejected": 0, "self_test": "failed"}
    return {"mutations_rejected": len(changes), "self_test": "passed"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("fixture", type=Path)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    data = json.loads(args.fixture.read_text(encoding="utf-8"))
    result = evaluate(data)
    if args.self_test:
        result.update(self_test(data))
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    raise SystemExit(0 if result["passed"] and result.get("self_test", "passed") == "passed" else 1)


if __name__ == "__main__":
    main()
