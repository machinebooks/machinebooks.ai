"""Synthetic, append-only SOC workshop; no service or asset is changed."""

import argparse
import copy
import hashlib
import json
import sqlite3
import sys
from pathlib import Path

from soc_ai_lab import (
    build_input, digest, hunt_candidates, parse_time, validate
)


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False)


def connect(path):
    db = sqlite3.connect(path)
    db.execute("PRAGMA foreign_keys = ON")
    db.execute(
        "CREATE TABLE IF NOT EXISTS receipts ("
        "seq INTEGER PRIMARY KEY, stage TEXT NOT NULL, "
        "body TEXT NOT NULL, sha256 TEXT NOT NULL)"
    )
    db.execute(
        "CREATE TABLE IF NOT EXISTS events ("
        "site TEXT NOT NULL, source TEXT NOT NULL, "
        "event_id TEXT NOT NULL, version INTEGER NOT NULL, "
        "body TEXT NOT NULL, PRIMARY KEY "
        "(site, source, event_id, version))"
    )
    db.execute(
        "CREATE TABLE IF NOT EXISTS cases ("
        "case_id TEXT PRIMARY KEY, site TEXT NOT NULL, "
        "version INTEGER NOT NULL, status TEXT NOT NULL, "
        "evidence_sha256 TEXT NOT NULL)"
    )
    return db


def last(db, stage):
    row = db.execute(
        "SELECT body FROM receipts WHERE stage = ? "
        "ORDER BY seq DESC LIMIT 1", (stage,)
    ).fetchone()
    return json.loads(row[0]) if row else None


def last_row(db, stage):
    return db.execute(
        "SELECT seq, body, sha256 FROM receipts "
        "WHERE stage = ? ORDER BY seq DESC LIMIT 1",
        (stage,),
    ).fetchone()


def require(db, stage, status=None):
    item = last(db, stage)
    if item is None or (status and item["status"] != status):
        raise ValueError("required stage incomplete: " + stage)
    return item


def emit(db, stage, status, **details):
    row = db.execute(
        "SELECT sha256 FROM receipts "
        "ORDER BY seq DESC LIMIT 1"
    ).fetchone()
    previous = row[0] if row else "GENESIS"
    body = {"stage": stage, "status": status, **details}
    checksum = hashlib.sha256(
        (previous + canonical(body)).encode("utf-8")
    ).hexdigest()
    db.execute(
        "INSERT INTO receipts(stage, body, sha256) "
        "VALUES (?, ?, ?)",
        (stage, canonical(body), checksum),
    )
    db.commit()
    print(canonical({**body, "receipt_sha256": checksum}))


def verify_chain(db):
    previous = "GENESIS"
    count = 0
    for body, checksum in db.execute(
        "SELECT body, sha256 FROM receipts ORDER BY seq"
    ):
        expected = hashlib.sha256(
            (previous + canonical(json.loads(body))).encode("utf-8")
        ).hexdigest()
        if checksum != expected:
            raise ValueError("receipt chain mismatch")
        previous = checksum
        count += 1
    return count


def mandate(db, record):
    item = record["workshop"]["mandate"]
    if item["authorized_site"] != record["site_id"]:
        raise ValueError("mandate site mismatch")
    if (item["start_utc"] != record["window_start_utc"]
            or item["end_utc"] != record["window_end_utc"]):
        raise ValueError("mandate window mismatch")
    emit(db, "mandate", "authorized", site=record["site_id"],
         window=[item["start_utc"], item["end_utc"]],
         primary=item["primary"], alternate=item["alternate"])


def ingest(db, record):
    require(db, "mandate", "authorized")
    build_input(record, "triage")
    item = record["workshop"]["ingestion"]
    source = item["source"]
    by_id = {event["id"]: event for event in record["evidence"]}
    inserted = 0
    replayed = 0
    for page in item["received_pages"]:
        if page not in item["expected_pages"]:
            raise ValueError("unexpected source page")
        for event_id in item["page_events"][page]:
            event = by_id[event_id]
            if event["site_id"] != record["site_id"]:
                raise ValueError("cross-site event rejected")
            existing = db.execute(
                "SELECT body FROM events WHERE site = ? AND "
                "source = ? AND event_id = ? AND version = ?",
                (record["site_id"], source, event_id,
                 event["version"]),
            ).fetchone()
            if existing and existing[0] != canonical(event):
                raise ValueError("same event version changed payload")
            cursor = db.execute(
                "INSERT OR IGNORE INTO events "
                "VALUES (?, ?, ?, ?, ?)",
                (record["site_id"], source, event_id,
                 event["version"], canonical(event)),
            )
            inserted += cursor.rowcount
            replayed += 1 - cursor.rowcount
    missing = sorted(
        set(item["expected_pages"]) - set(item["received_pages"])
    )
    db.commit()
    emit(db, "ingest", "partial" if missing else "complete",
         inserted=inserted, replayed=replayed,
         expected_pages=len(item["expected_pages"]),
         received_pages=len(item["received_pages"]),
         missing_pages=missing,
         stored=db.execute("SELECT count(*) FROM events").fetchone()[0])


def create_case(db, record):
    ingested = require(db, "ingest")
    stored = [json.loads(row[0]) for row in db.execute(
        "SELECT body FROM events WHERE site = ? "
        "ORDER BY event_id", (record["site_id"],)
    )]
    expected_evidence = sorted(
        record["evidence"], key=lambda item: item["id"]
    )
    if stored != expected_evidence:
        raise ValueError("stored evidence differs from fixture")
    version = record["workshop"]["case_version"]
    source_hash = digest(stored)
    state = "open_partial" if ingested["missing_pages"] else "open"
    current = db.execute(
        "SELECT site, version, status, evidence_sha256 "
        "FROM cases WHERE case_id = ?", (record["case_id"],)
    ).fetchone()
    expected = (record["site_id"], version, state, source_hash)
    if current and current != expected:
        raise ValueError("case version conflict")
    if not current:
        db.execute(
            "INSERT INTO cases VALUES (?, ?, ?, ?, ?)",
            (record["case_id"], *expected),
        )
        db.commit()
    emit(db, "case", state, case_id=record["case_id"],
         version=version, site=record["site_id"],
         evidence_sha256=source_hash,
         reused=bool(current), source_gap=ingested["missing_pages"])


def triage(db, record, receipt_path):
    ingested = require(db, "ingest")
    case = require(db, "case")
    if case["version"] != record["workshop"]["case_version"]:
        raise ValueError("stale case version")
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    payload = build_input(record, "triage")
    if receipt.get("task") != "triage":
        raise ValueError("triage receipt required")
    if receipt.get("input_sha256") != digest(payload):
        raise ValueError("input hash mismatch")
    if receipt.get("status") != "awaiting_l1_review":
        raise ValueError("model output rejected")
    if receipt.get("proposal_sha256") != digest(
            receipt.get("proposal")):
        raise ValueError("proposal hash mismatch")
    if validate(record, payload, receipt["proposal"]):
        raise ValueError("proposal fails policy validation")
    if ingested["stored"] != len(record["evidence"]):
        raise ValueError("case evidence not fully received")
    stored = {
        row[0]: json.loads(row[1]) for row in db.execute(
            "SELECT event_id, body FROM events WHERE site = ?",
            (record["site_id"],)
        )
    }
    if stored != {item["id"]: item for item in record["evidence"]}:
        raise ValueError("stored evidence differs from model input")
    emit(db, "triage", "awaiting_human_review",
         backend=receipt["backend"],
         model_id=receipt["model_id"],
         case_id=record["case_id"],
         proposal=receipt["proposal"],
         proposal_sha256=receipt["proposal_sha256"],
         source_gap=ingested["missing_pages"])


def review(db, record, finding, reviewer, reason,
           corrected_path):
    item = require(db, "triage", "awaiting_human_review")
    triage_row = last_row(db, "triage")
    case = require(db, "case")
    transfer = last(db, "shift")
    expected = (transfer["recipient"] if transfer else
                record["workshop"]["mandate"]["primary"])
    if reviewer != expected or not reason or not reason.strip():
        raise ValueError("reviewer or reason missing from mandate")
    status = ("held_for_revision" if finding == "unsupported_claim"
              else "approved_for_handoff")
    corrected = None
    corrected_hash = None
    if status == "approved_for_handoff":
        if corrected_path is None:
            raise ValueError("corrected proposal required")
        corrected = json.loads(corrected_path.read_text(
            encoding="utf-8"))
        payload = build_input(record, "triage")
        errors = validate(record, payload, corrected)
        if errors:
            raise ValueError("corrected proposal fails contract")
        corrected_hash = digest(corrected)
        if corrected_hash == item["proposal_sha256"]:
            raise ValueError("proposal was not corrected")
    emit(db, "review", status, case_id=record["case_id"],
         version=case["version"], reviewer=reviewer,
         finding=finding, reason=reason,
         original_proposal_sha256=item["proposal_sha256"],
         corrected_proposal_sha256=corrected_hash,
         corrected_proposal=corrected,
         triage_seq=triage_row[0],
         triage_sha256=triage_row[2],
         simulation=True)


def handoff(db, record, ack_version):
    review_item = require(db, "review", "approved_for_handoff")
    triage_row = last_row(db, "triage")
    review_row = last_row(db, "review")
    if (review_item["triage_seq"] != triage_row[0]
            or review_item["triage_sha256"] != triage_row[2]):
        raise ValueError("latest proposal has no matching review")
    transfer = require(db, "shift", "acknowledged")
    report = record["workshop"]["support"]
    if not report["owner_unknown"]:
        raise ValueError("support report changed")
    package_version = require(db, "case")["version"]
    if ack_version != package_version:
        raise ValueError("stale L2 acknowledgment")
    emit(db, "handoff", "acknowledged", n1=report["report_id"],
         l1=transfer["recipient"],
         l2=record["workshop"]["mandate"]["action_approver"],
         package_version=package_version,
         ack_version=ack_version,
         triage_seq=triage_row[0],
         triage_sha256=triage_row[2],
         review_seq=review_row[0],
         review_sha256=review_row[2],
         corrected_proposal_sha256=(
             review_item["corrected_proposal_sha256"]
         ),
         source_gap=require(db, "case")["source_gap"])


def current_handoff(db):
    handed = last(db, "handoff")
    triage_row = last_row(db, "triage")
    review_row = last_row(db, "review")
    if not handed or not triage_row or not review_row:
        return False
    reviewed = json.loads(review_row[1])
    return bool(
        handed["status"] == "acknowledged"
        and reviewed["status"] == "approved_for_handoff"
        and handed["triage_seq"] == triage_row[0]
        and handed["triage_sha256"] == triage_row[2]
        and handed["review_seq"] == review_row[0]
        and handed["review_sha256"] == review_row[2]
        and reviewed["triage_seq"] == triage_row[0]
        and reviewed["triage_sha256"] == triage_row[2]
        and handed["corrected_proposal_sha256"] ==
        reviewed["corrected_proposal_sha256"]
    )


def shift(db, record, ack_version):
    case = require(db, "case")
    require(db, "storm", "degraded")
    transfer = record["workshop"]["shift"]
    if ack_version != case["version"]:
        raise ValueError("stale shift acknowledgment")
    if (transfer["from"] != record["workshop"]["mandate"]["primary"]
            or transfer["to"] != record["workshop"]["mandate"]["alternate"]):
        raise ValueError("shift recipient not in mandate")
    emit(db, "shift", "acknowledged", case_id=record["case_id"],
         version=case["version"], sender=transfer["from"],
         recipient=transfer["to"], reason=transfer["reason"],
         source_gap=case["source_gap"])


def action(db, record, approver):
    require(db, "handoff", "acknowledged")
    if not current_handoff(db):
        raise ValueError("latest proposal has no matching L2 ack")
    item = record["workshop"]["action"]
    if approver != item["approved_by"]:
        raise ValueError("action approver role does not match")
    if last(db, "action") is not None:
        raise ValueError("action request already recorded")
    emit(db, "action", "pending_effect",
         request_id=item["request_id"], kind=item["kind"],
         requested_utc=item["requested_utc"],
         approver=approver, rollback=item["rollback"],
         simulation=True)


def effect(db, record, receipt_path):
    request = require(db, "action", "pending_effect")
    if not current_handoff(db):
        raise ValueError("action context no longer current")
    action_seq = last_row(db, "action")[0]
    if receipt_path is None:
        emit(db, "effect", "unverified", observed=False,
             request_id=request["request_id"],
             action_seq=action_seq, simulation=True)
        return
    observation = json.loads(receipt_path.read_text(
        encoding="utf-8"))
    action_spec = record["workshop"]["action"]
    asset = action_spec.get(
        "asset_id", request["kind"].removeprefix("isolate_"))
    state = action_spec.get("expected_state", "isolated")
    source = action_spec.get("observation_source",
                             "synthetic_edr")
    if (observation.get("request_id") != request["request_id"]
            or observation.get("site_id") != record["site_id"]
            or observation.get("asset_id") != asset
            or observation.get("state") != state
            or observation.get("source") != source
            or not observation.get("observation_id")
            or not observation.get("observed_utc")):
        raise ValueError("effect observation does not match request")
    if (parse_time(observation["observed_utc"])
            < parse_time(request["requested_utc"])):
        raise ValueError("effect observation predates request")
    emit(db, "effect", "simulated_verified",
         observed=True, simulation=True,
         request_id=request["request_id"],
         action_seq=action_seq,
         observation_sha256=digest(observation),
         source=observation["source"])


def metrics(db, record):
    verify_chain(db)
    ingested = require(db, "ingest")
    triaged = last(db, "triage")
    reviewed = last(db, "review")
    handed = last(db, "handoff")
    shifted = last(db, "shift")
    effected = last(db, "effect")
    triage_row = last_row(db, "triage")
    action_row = last_row(db, "action")
    current_review = bool(
        reviewed and triage_row
        and reviewed["triage_seq"] == triage_row[0]
        and reviewed["triage_sha256"] == triage_row[2]
    )
    current_effect = bool(
        effected and action_row
        and effected["action_seq"] == action_row[0]
        and effected["request_id"] == json.loads(
            action_row[1]
        )["request_id"]
    )
    hunted = None
    for row in db.execute(
        "SELECT body FROM receipts WHERE stage = ? "
        "ORDER BY seq DESC", ("hunt",)
    ):
        item = json.loads(row[0])
        if item["status"] == "awaiting_l1_review":
            hunted = item
            break
    emit(db, "metrics", "degraded" if ingested["missing_pages"]
         else "complete",
         page_coverage=(f'{ingested["received_pages"]}/'
                        f'{ingested["expected_pages"]}'),
         case_count=db.execute(
             "SELECT count(*) FROM cases"
         ).fetchone()[0],
         review_pending=bool(triaged and not current_review),
         review_receipt_recorded=current_review,
         l2_ack=current_handoff(db),
         shift_ack=bool(shifted and shifted["status"] == "acknowledged"),
         hunt_candidates=len(hunted["candidate_ids"])
         if hunted else 0,
         action_verified=bool(current_handoff(db) and current_effect and
                              effected["status"] ==
                              "simulated_verified"),
         case_closed=False, site=record["site_id"])


def hunt(db, record, negative):
    case = require(db, "case")
    rows = db.execute(
        "SELECT body FROM events WHERE site = ? "
        "ORDER BY event_id", (case["site"],)
    ).fetchall()
    evidence = [json.loads(row[0]) for row in rows]
    if digest(evidence) != case["evidence_sha256"]:
        raise ValueError("stored evidence changed since case version")
    sample = copy.deepcopy(record)
    sample["evidence"] = evidence
    if negative:
        mutation = record["workshop"].get("hunt", {}).get(
            "negative_mutation", {
                "event_id": "E-03", "field": "host",
                "value": "E-99",
            })
        for event in sample["evidence"]:
            if event["id"] == mutation["event_id"]:
                event[mutation["field"]] = mutation["value"]
    ids = hunt_candidates(sample)
    emit(db, "hunt", "negative_control" if negative
         else "awaiting_l1_review", candidate_ids=ids,
         query_budget=record["query_budget"],
         finding="correlation_only_not_intrusion")


def storm(db, backlog):
    item = require(db, "ingest")
    if backlog < 0:
        raise ValueError("negative backlog")
    degraded = bool(item["missing_pages"]) or backlog > 5
    emit(db, "storm", "degraded" if degraded else "normal",
         backlog=backlog, missing_pages=item["missing_pages"],
         dropped=0, mode="manual_review" if degraded
         else "normal_review")


def federation(db, record, site):
    require(db, "mandate", "authorized")
    if site != record["site_id"]:
        raise ValueError("cross-site read rejected")
    count = db.execute(
        "SELECT count(*) FROM events WHERE site = ?", (site,)
    ).fetchone()[0]
    emit(db, "federation", "authorized", site=site,
         visible_events=count)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=(
        "mandate", "ingest", "case", "triage", "review",
        "shift",
        "handoff", "action",
        "effect", "hunt", "storm", "metrics", "restore",
        "federation"))
    parser.add_argument("--fixture", type=Path,
                        default=Path(__file__).with_name(
                            "soc-ai-fixture.json"))
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--ai-receipt", type=Path)
    parser.add_argument("--finding", choices=(
        "cited_and_limited", "unsupported_claim"))
    parser.add_argument("--reviewer")
    parser.add_argument("--reason")
    parser.add_argument("--corrected-proposal", type=Path)
    parser.add_argument("--ack-version", type=int)
    parser.add_argument("--approver")
    parser.add_argument("--effect-receipt", type=Path)
    parser.add_argument("--site")
    parser.add_argument("--negative-control", action="store_true")
    parser.add_argument("--backlog", type=int, default=0)
    args = parser.parse_args()
    record = json.loads(args.fixture.read_text(encoding="utf-8"))
    db = connect(args.db)
    try:
        verify_chain(db)
        if args.stage == "mandate":
            mandate(db, record)
        elif args.stage == "ingest":
            ingest(db, record)
        elif args.stage == "case":
            create_case(db, record)
        elif args.stage == "triage":
            if not args.ai_receipt:
                parser.error("triage needs --ai-receipt")
            triage(db, record, args.ai_receipt)
        elif args.stage == "review":
            if not args.finding:
                parser.error("review needs --finding")
            review(db, record, args.finding,
                   args.reviewer, args.reason,
                   args.corrected_proposal)
        elif args.stage == "handoff":
            handoff(db, record, args.ack_version)
        elif args.stage == "shift":
            shift(db, record, args.ack_version)
        elif args.stage == "action":
            action(db, record, args.approver)
        elif args.stage == "effect":
            effect(db, record, args.effect_receipt)
        elif args.stage == "metrics":
            metrics(db, record)
        elif args.stage == "hunt":
            hunt(db, record, args.negative_control)
        elif args.stage == "storm":
            storm(db, args.backlog)
        elif args.stage == "restore":
            print(canonical({"stage": "restore", "status": "verified",
                             "receipts": verify_chain(db)}))
        elif args.stage == "federation":
            federation(db, record, args.site)
    finally:
        db.close()


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, sqlite3.Error) as error:
        print(canonical({"status": "rejected", "reason": str(error)}),
              file=sys.stderr)
        raise SystemExit(2)
