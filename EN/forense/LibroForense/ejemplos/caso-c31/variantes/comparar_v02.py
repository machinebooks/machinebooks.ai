import argparse
import csv
import hashlib
import json
from datetime import datetime
from pathlib import Path


FILES = {"politica-efectiva-v02.csv", "accesos-v02.csv", "alcance-v02.json"}
BODY_MEANING = "bytes del cuerpo de respuesta declarados por el registro; no captura de red independiente"


def utc(value):
    if not value.endswith("Z"):
        raise ValueError(f"timestamp is not UTC: {value}")
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def rows(path):
    with path.open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


def analyze(folder, original):
    manifest = json.loads((folder / "manifiesto-v02.json").read_text(encoding="utf-8"))
    entries = manifest["files"]
    if manifest["delivery_id"] != "C31-V02" or {entry["name"] for entry in entries} != FILES or len(entries) != 3:
        raise ValueError("unexpected delivery manifest")
    for entry in entries:
        raw = (folder / entry["name"]).read_bytes()
        if len(raw) != entry["size_bytes"] or hashlib.sha256(raw).hexdigest() != entry["sha256"]:
            raise ValueError(f"manifest mismatch: {entry['name']}")

    scope = json.loads((folder / "alcance-v02.json").read_text(encoding="utf-8"))
    base_manifest = json.loads((original / "manifiesto.json").read_text(encoding="utf-8"))
    for entry in base_manifest["files"]:
        raw = (original / entry["name"]).read_bytes()
        if len(raw) != entry["size_bytes"] or hashlib.sha256(raw).hexdigest() != entry["sha256"]:
            raise ValueError(f"original manifest mismatch: {entry['name']}")
    if scope["case_id"] != base_manifest["case_id"] or scope["delivery_id"] != manifest["delivery_id"]:
        raise ValueError("case or delivery mismatch")
    object_bytes = (original / "objeto-a31.csv").read_bytes()
    if object_bytes != (original / "lote-a.csv").read_bytes():
        raise ValueError("original package does not identify local object copy")
    object_digest = hashlib.sha256(object_bytes).hexdigest()
    object_info = scope["object"]
    window_start = utc(scope["window"]["from_utc"])
    window_end = utc(scope["window"]["to_utc"])
    if not window_start < window_end:
        raise ValueError("invalid audit window")

    policies = rows(folder / "politica-efectiva-v02.csv")
    accesses = rows(folder / "accesos-v02.csv")
    claim = scope["audit_declares"]
    if not (claim["all_auth_modes"] and claim["success_and_failure"] and claim["complete_for_object_version_window"]):
        raise ValueError("coverage claim is insufficient for this exercise")
    if claim["body_bytes_meaning"] != BODY_MEANING:
        raise ValueError("body byte semantics differ from the declared exercise")
    if len(accesses) != claim["expected_rows"]:
        raise ValueError("row count does not match declared coverage")
    sequences = [int(row["sequence"]) for row in accesses]
    if sequences != list(range(claim["first_sequence"], claim["last_sequence"] + 1)):
        raise ValueError("sequence gap or unexpected order")

    intervals = []
    for row in policies:
        if any(row[key] != object_info[key] for key in ("tenant", "object_id", "version")):
            raise ValueError("policy belongs to another object")
        start, end = utc(row["effective_from_utc"]), utc(row["effective_until_utc"])
        utc(row["time_utc"])
        if start >= end:
            raise ValueError("invalid policy interval")
        intervals.append((start, end, row["policy"]))
    intervals.sort()
    if not intervals or intervals[0][0] > window_start or intervals[-1][1] < window_end:
        raise ValueError("policy does not cover audit window")
    if any(left[1] != right[0] for left, right in zip(intervals, intervals[1:])):
        raise ValueError("policy gap or overlap")

    anonymous_success = []
    anonymous_denied = []
    conflicts = []
    for row in accesses:
        if any(row[key] != object_info[key] for key in ("tenant", "object_id", "version")):
            raise ValueError("access belongs to another object")
        if row["object_sha256"] != object_digest:
            raise ValueError("access cites a different object digest")
        when = utc(row["time_utc"])
        if not window_start <= when < window_end:
            raise ValueError("access outside declared window")
        active = [policy for start, end, policy in intervals if start <= when < end]
        if len(active) != 1:
            raise ValueError("ambiguous effective policy")
        if row["auth_mode"] == "anonymous":
            if row["response"] == "200" and row["body_bytes"] == str(len(object_bytes)) and active[0] == "anyone_with_link":
                anonymous_success.append(row["event_id"])
            elif row["response"] == "403" and row["body_bytes"] == "0":
                anonymous_denied.append(row["event_id"])
            elif row["response"] == "200":
                conflicts.append(row["event_id"])

    return {
        "case_id": scope["case_id"],
        "delivery_id": scope["delivery_id"],
        "structural_coverage_checks_passed": True,
        "policy_access_consistent": not conflicts,
        "declared_window": scope["window"],
        "anonymous_success_event_ids": anonymous_success,
        "anonymous_denied_event_ids": anonymous_denied,
        "policy_access_conflict_event_ids": conflicts,
        "human_reader_identified": False,
        "outside_window_covered": False,
        "real_provider_provenance_authenticated": False,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", type=Path, default=Path(__file__).parent)
    parser.add_argument("--original-dir", type=Path, default=Path(__file__).parent.parent)
    args = parser.parse_args()
    print(json.dumps(analyze(args.data_dir, args.original_dir), ensure_ascii=False, indent=2))
