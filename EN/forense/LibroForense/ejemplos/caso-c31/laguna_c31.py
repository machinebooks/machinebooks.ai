import argparse
import csv
import json
from pathlib import Path

from recorrido_c31 import ROOT, verified_case


def rows(path, key):
    with path.open(encoding="utf-8", newline="") as source:
        return {
            row[key]: row for row in csv.DictReader(source)
        }


def query(folder):
    verified_case(folder)
    policy = rows(
        folder / "variantes/politica-efectiva-v02.csv",
        "event_id",
    )
    access = rows(
        folder / "variantes/accesos-v02.csv",
        "event_id",
    )
    before = access["AV31-101"]["time_utc"]
    cut = policy["PV31-03"]["effective_from_utc"]
    after = access["AV31-103"]["time_utc"]
    if not before < cut < after:
        raise ValueError("event/policy chronology conflict")
    wanted = {
        "decision_rule", "decision_reason", "cache_route",
    }
    return {
        "case_id": "C-31",
        "AV31-101_before_PV31-03": True,
        "AV31-103_after_PV31-03": True,
        "missing_request_decision_fields": sorted(
            wanted - set(access["AV31-101"])
        ),
        "decision_mechanism": "undetermined",
        "real_provider_provenance": "unverified",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", type=Path, default=ROOT)
    args = parser.parse_args()
    try:
        print(json.dumps(query(args.data_dir), indent=2))
    except (OSError, KeyError, ValueError) as error:
        raise SystemExit(f"BLOCKED: {error}") from None
