import argparse
import csv
import hashlib
import json
from datetime import datetime, timezone
from email import policy
from email.parser import BytesParser
from email.utils import parsedate_to_datetime
from pathlib import Path


EXPECTED = {"F-01": "autenticacion.csv", "F-02": "documentos.csv", "F-03": "aviso.eml"}
AUTH_COLUMNS = {"event_id", "occurred_at", "account", "session_id", "mechanism", "client"}
DOC_COLUMNS = {"event_id", "occurred_at", "document_id", "session_id", "job_id", "action"}


def utc(value):
    if not value.endswith("Z"):
        raise ValueError("timestamp without explicit UTC Z")
    instant = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if instant.utcoffset() != timezone.utc.utcoffset(instant):
        raise ValueError("timestamp not UTC")
    return instant


def read_csv(path, columns):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if set(reader.fieldnames or ()) != columns:
            raise ValueError(f"unexpected columns: {path.name}")
        rows = list(reader)
    if any(None in row or not all(row.values()) for row in rows):
        raise ValueError(f"incomplete row: {path.name}")
    for row in rows:
        utc(row["occurred_at"])
    return rows


def analyze(folder):
    manifest = json.loads((folder / "manifiesto.json").read_text(encoding="utf-8"))
    sources = manifest["sources"]
    if manifest["case_id"] != "D-44" or {s["source_id"]: s["file"] for s in sources} != EXPECTED:
        raise ValueError("unexpected source inventory")
    for source in sources:
        raw = (folder / source["file"]).read_bytes()
        if len(raw) != source["size_bytes"] or hashlib.sha256(raw).hexdigest() != source["sha256"]:
            raise ValueError(f"source mismatch: {source['source_id']}")
    auth = read_csv(folder / EXPECTED["F-01"], AUTH_COLUMNS)
    docs = read_csv(folder / EXPECTED["F-02"], DOC_COLUMNS)
    if [row["event_id"] for row in auth] != sources[0]["event_ids"]:
        raise ValueError("authentication event inventory changed")
    if [row["event_id"] for row in docs] != sources[1]["event_ids"]:
        raise ValueError("document event inventory changed")
    if any(row["document_id"] != "D-44" for row in docs):
        raise ValueError("document outside D-44 scope")
    job_sessions = {row["session_id"] for row in docs
                    if row["job_id"] == "job-59"}
    auth_sessions = {row["session_id"] for row in auth}
    if len(job_sessions) != 1 or not job_sessions <= auth_sessions:
        raise ValueError("job-59 session link unsupported")
    mail = BytesParser(policy=policy.default).parsebytes((folder / EXPECTED["F-03"]).read_bytes())
    date = parsedate_to_datetime(mail["Date"])
    if date.tzinfo is None or date.utcoffset() != timezone.utc.utcoffset(date):
        raise ValueError("mail date not UTC")
    body = mail.get_body(preferencelist=("plain",)).get_content()
    if (mail["X-Case-Job"] != "job-59"
            or "D-44" not in str(mail["Subject"])
            or "D-44" not in body
            or "solicitado" not in body):
        raise ValueError("notice does not describe job-59 request")
    timeline = []
    for row in auth:
        timeline.append({"utc": row["occurred_at"], "id": row["event_id"], "source": "F-01", "event": row["mechanism"]})
    for row in docs:
        timeline.append({"utc": row["occurred_at"], "id": row["event_id"], "source": "F-02", "event": row["action"], "job": row["job_id"]})
    timeline.append({"utc": date.isoformat().replace("+00:00", "Z"), "id": "C-01", "source": "F-03", "event": "request_notice", "job": "job-59"})
    timeline.sort(key=lambda event: (event["utc"], event["id"]))
    requests = [r["event_id"] for r in docs if r["job_id"] == "job-59" and r["action"] == "export_requested"]
    queued = [r["event_id"] for r in docs if r["job_id"] == "job-59" and r["action"] == "export_queued"]
    terminal = [r["event_id"] for r in docs if r["job_id"] == "job-59" and r["action"] in {"export_completed", "export_failed"}]
    return {
        "case_id": "D-44", "verified_sources": len(sources), "timeline": timeline,
        "job_59": {"requested_ids": requests, "queued_ids": queued, "terminal_ids_in_sample": terminal},
        "claims": {"H-01_download": "unsupported_by_supplied_sources",
                   "H-02_request": "observed_in_F-02" if requests else "not_observed",
                   "H-03_completion": "pending_terminal_source" if not terminal else "review_terminal_semantics"},
        "human_operator": "undetermined",
        "coverage": "filtered educational files; absent terminal row does not prove noncompletion",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", type=Path, default=Path(__file__).parent)
    args = parser.parse_args()
    try:
        print(json.dumps(analyze(args.data_dir), ensure_ascii=False, indent=2))
    except (OSError, KeyError, TypeError, ValueError) as exc:
        raise SystemExit(f"BLOCKED: {exc}") from None
