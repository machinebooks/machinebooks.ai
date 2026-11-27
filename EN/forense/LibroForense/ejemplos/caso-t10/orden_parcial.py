import argparse
import hashlib
import json
from datetime import datetime, timedelta
from pathlib import Path


def parse_utc(value):
    if not value.endswith("Z"):
        raise ValueError(f"timestamp is not UTC: {value}")
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def analyze(folder):
    manifest = json.loads((folder / "manifiesto.json").read_text(encoding="utf-8"))
    if manifest["file"] != "eventos.json":
        raise ValueError("unexpected manifest file")
    raw = (folder / manifest["file"]).read_bytes()
    if len(raw) != manifest["size_bytes"] or hashlib.sha256(raw).hexdigest() != manifest["sha256"]:
        raise ValueError("manifest mismatch")
    data = json.loads(raw)
    if data["case_id"] != manifest["case_id"]:
        raise ValueError("case_id mismatch")

    events = data["events"]
    if len({event["id"] for event in events}) != len(events):
        raise ValueError("duplicate event id")
    windows = {}
    ingestion = {}
    for event in events:
        uncertainty = event["uncertainty_ms"]
        if not isinstance(uncertainty, int) or uncertainty < 0:
            raise ValueError(f"invalid uncertainty: {event['id']}")
        center = parse_utc(event["recorded_at_utc"])
        span = timedelta(milliseconds=uncertainty)
        windows[event["id"]] = (center - span, center + span)
        ingestion[event["id"]] = parse_utc(event["ingested_at_utc"])

    certain = []
    unresolved = []
    ids = sorted(windows)
    for index, first in enumerate(ids):
        for second in ids[index + 1:]:
            if windows[first][1] < windows[second][0]:
                certain.append([first, second])
            elif windows[second][1] < windows[first][0]:
                certain.append([second, first])
            else:
                unresolved.append([first, second])

    ingestion_order = sorted(ids, key=lambda key: (ingestion[key], key))
    positions = {key: index for index, key in enumerate(ingestion_order)}
    conflicts = [pair for pair in certain if positions[pair[0]] > positions[pair[1]]]
    return {
        "case_id": data["case_id"],
        "certain_before": certain,
        "unresolved_pairs": unresolved,
        "ingestion_order": ingestion_order,
        "ingestion_order_conflicts": conflicts,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", type=Path, default=Path(__file__).parent)
    args = parser.parse_args()
    print(json.dumps(analyze(args.data_dir), ensure_ascii=False, indent=2))
