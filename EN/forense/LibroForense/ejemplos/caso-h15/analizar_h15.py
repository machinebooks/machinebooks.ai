import argparse
import csv
import hashlib
import json
from datetime import datetime
from pathlib import Path


def load_rows(path):
    with path.open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


def validate_time(value):
    if not value.endswith("Z"):
        raise ValueError(f"timestamp is not UTC: {value}")
    datetime.fromisoformat(value.replace("Z", "+00:00"))


def analyze(folder):
    manifest = json.loads((folder / "manifiesto.json").read_text(encoding="utf-8"))
    names = [item["name"] for item in manifest["files"]]
    if len(names) != 3 or set(names) != {"procesos.csv", "tareas.csv", "sesiones.csv"}:
        raise ValueError("unexpected manifest file list")
    for item in manifest["files"]:
        path = folder / item["name"]
        raw = path.read_bytes()
        if len(raw) != item["size_bytes"] or hashlib.sha256(raw).hexdigest() != item["sha256"]:
            raise ValueError(f"manifest mismatch: {item['name']}")

    processes = load_rows(folder / "procesos.csv")
    tasks = load_rows(folder / "tareas.csv")
    sessions = load_rows(folder / "sesiones.csv")
    for row in processes:
        validate_time(row["time_utc"])
    for row in tasks:
        validate_time(row["trigger_utc"])
    for row in sessions:
        validate_time(row["opened_utc"])

    starts = [row for row in processes if row["action"] == "start"]
    links = []
    for task in tasks:
        candidates = [row for row in starts if row["run_id"] == task["run_id"] and row["host"] == task["host"]]
        if len(candidates) != 1:
            raise ValueError(f"run_id is ambiguous: {task['run_id']}")
        process = candidates[0]
        if process["account"] != task["declared_account"]:
            raise ValueError(f"account mismatch: {task['run_id']}")
        links.append({"task_id": task["task_id"], "run_id": task["run_id"], "process_key": process["process_key"]})

    pid_keys = {}
    for row in processes:
        pid_keys.setdefault(row["pid"], set()).add(row["process_key"])
    reuse = [{"pid": pid, "process_keys": sorted(keys)} for pid, keys in sorted(pid_keys.items()) if len(keys) > 1]
    return {
        "case_id": manifest["case_id"],
        "files_verified": len(manifest["files"]),
        "linked_runs": links,
        "pid_reuse": reuse,
        "interactive_sessions_without_run_link": [row["session_id"] for row in sessions if row["mechanism"] == "interactive"],
        "human_operator": "undetermined",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", type=Path, default=Path(__file__).parent)
    args = parser.parse_args()
    print(json.dumps(analyze(args.data_dir), ensure_ascii=False, indent=2))
