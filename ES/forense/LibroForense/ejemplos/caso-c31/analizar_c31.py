import argparse
import csv
import hashlib
import json
from datetime import datetime
from pathlib import Path


EXPECTED_FILES = {
    "lote-a.csv", "lote-b.csv", "objeto-a31.csv", "objeto-b31.csv",
    "host.csv", "gateway.csv", "cloud.csv", "accesos.csv", "cobertura.json",
}


def rows(path):
    with path.open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


def utc(value):
    if not value.endswith("Z"):
        raise ValueError(f"timestamp is not UTC: {value}")
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def analyze(folder):
    manifest = json.loads((folder / "manifiesto.json").read_text(encoding="utf-8"))
    names = [item["name"] for item in manifest["files"]]
    if len(names) != len(EXPECTED_FILES) or set(names) != EXPECTED_FILES:
        raise ValueError("unexpected manifest file list")
    for item in manifest["files"]:
        raw = (folder / item["name"]).read_bytes()
        if len(raw) != item["size_bytes"] or hashlib.sha256(raw).hexdigest() != item["sha256"]:
            raise ValueError(f"manifest mismatch: {item['name']}")

    host = rows(folder / "host.csv")
    gateway = rows(folder / "gateway.csv")
    cloud = rows(folder / "cloud.csv")
    access = rows(folder / "accesos.csv")
    coverage = json.loads((folder / "cobertura.json").read_text(encoding="utf-8"))
    if coverage["case_id"] != manifest["case_id"]:
        raise ValueError("case_id mismatch")
    for source in (host, gateway, cloud, access):
        for row in source:
            utc(row["time_utc"])
    utc(coverage["access"]["from_utc"])
    utc(coverage["access"]["to_utc"])

    batch_a = (folder / "lote-a.csv").read_bytes()
    batch_b = (folder / "lote-b.csv").read_bytes()
    object_a = (folder / "objeto-a31.csv").read_bytes()
    object_b = (folder / "objeto-b31.csv").read_bytes()
    digest_a = hashlib.sha256(batch_a).hexdigest()
    digest_b = hashlib.sha256(batch_b).hexdigest()
    object_digest_a = hashlib.sha256(object_a).hexdigest()
    object_digest_b = hashlib.sha256(object_b).hexdigest()
    a_read = [row for row in host if row["action"] == "read" and row["batch_sha256"] == digest_a]
    a_gateway = [row for row in gateway if row["tenant"] == "A" and a_read and row["request_id"] == a_read[0]["request_id"] and row["host"] == a_read[0]["host"]]
    a_created = [row for row in cloud if row["tenant"] == "A" and row["state"] == "object_created" and a_gateway and row["request_id"] == a_gateway[0]["request_id"] and row["object_sha256"] == digest_a == object_digest_a and row["size_bytes"] == str(len(object_a))]
    b_created = [row for row in cloud if row["tenant"] == "B" and row["state"] == "object_created" and row["object_sha256"] == digest_b == object_digest_b and row["size_bytes"] == str(len(object_b))]
    links = [row for row in cloud if row["tenant"] == "A" and a_created and row["object_id"] == a_created[0]["object_id"] and row["request_id"] == a_created[0]["request_id"] and row["object_sha256"] == object_digest_a and row["state"] == "link_configuration_active" and row["scope"] == "anyone_with_link"]
    external_reads = [row["event_id"] for row in access if row["object_id"] == "obj-a31" and row["auth_mode"] == "anonymous" and row["response"] == "200"]
    candidate = len(a_read) == len(a_gateway) == len(a_created) == 1
    candidate_time_order = (utc(a_read[0]["time_utc"]) <= utc(a_gateway[0]["time_utc"]) <= utc(a_created[0]["time_utc"])) if candidate else None

    return {
        "case_id": manifest["case_id"],
        "verified_source_files": len(names),
        "object_a_bytes_equal_batch_a": object_a == batch_a,
        "object_b_same_size_different_bytes": len(object_b) == len(object_a) and object_b != object_a,
        "a_candidate_ids": [a_read[0]["event_id"], a_gateway[0]["flow_id"], a_created[0]["event_id"]] if candidate else [],
        "a_candidate_time_order": candidate_time_order,
        "b_object_id": b_created[0]["object_id"] if len(b_created) == 1 else None,
        "link_state_ids": [row["event_id"] for row in links],
        "observed_access_ids": [row["event_id"] for row in access if row["object_id"] == "obj-a31"],
        "external_read_ids_in_supplied_log": external_reads,
        "anonymous_reads_covered": coverage["access"]["includes_anonymous"],
        "complete_outside_window": coverage["access"]["complete_outside_window"],
        "human_operator": "undetermined",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", type=Path, default=Path(__file__).parent)
    args = parser.parse_args()
    print(json.dumps(analyze(args.data_dir), ensure_ascii=False, indent=2))
