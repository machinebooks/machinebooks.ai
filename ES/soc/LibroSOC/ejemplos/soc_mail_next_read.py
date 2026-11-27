"""Bounded, synthetic next-read exercise for C-MAIL-02."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

from soc_taller import connect, emit, last, require, verify_chain


HERE = Path(__file__).resolve().parent


def digest(value):
    raw = json.dumps(value, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def choose(raw, fixture):
    answer = raw["raw_response"]["choices"][0][
        "message"]["content"]
    proposal = json.loads(answer)
    if not isinstance(proposal, dict):
        raise ValueError("next-read proposal must be an object")
    required = {
        "case_id", "site_id", "tool", "cited_ids", "question",
        "expected_discriminator", "stop_condition",
    }
    if set(proposal) != required:
        raise ValueError("next-read schema differs")
    if (proposal["case_id"] != fixture["case_id"]
            or proposal["site_id"] != fixture["site_id"]):
        raise ValueError("case or site mismatch")
    if proposal["tool"] not in ("read_identity", "read_change"):
        raise ValueError("read outside remaining budget")
    ids = {item["id"] for item in fixture["evidence"]}
    citations = proposal["cited_ids"]
    if (not isinstance(citations, list) or not citations
            or any(not isinstance(item, str) or item not in ids
                   for item in citations)):
        raise ValueError("missing or invented citations")
    for key in ("question", "expected_discriminator",
                "stop_condition"):
        if (not isinstance(proposal[key], str)
                or not proposal[key].strip()):
            raise ValueError(key + " must be a reasoned string")
    if (proposal["tool"] == "read_identity"
            and "P-02" not in citations):
        raise ValueError("identity read lacks event citation")
    if (proposal["tool"] == "read_change"
            and "P-06" not in citations):
        raise ValueError("change read lacks event citation")
    if ("successful authentication" in
            proposal["question"].lower()):
        raise ValueError("question repeats known P-02 result")
    return proposal


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", choices=("model", "baseline"),
                        required=True)
    parser.add_argument("--raw", type=Path)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    fixture = read_json(HERE / "soc-mail-fixture.json")
    replies = read_json(HERE / "soc-mail-next-read-results.json")
    if args.source == "model":
        if not args.raw:
            parser.error("model source needs --raw")
        raw = read_json(args.raw)
        provided = raw["case_input"]
        expected = [item for item in fixture["evidence"]
                    if item["id"] in (
                        "P-02", "P-03", "P-04", "P-05", "P-06")]
        if (provided["case_id"] != fixture["case_id"]
                or provided["site_id"] != fixture["site_id"]
                or provided["evidence"] != expected
                or provided["query_slots_remaining"] != 1):
            raise ValueError("raw request differs from case input")
        proposal = choose(raw, fixture)
        model_id = raw["raw_response"].get("model", "unknown")
        source_sha = hashlib.sha256(args.raw.read_bytes()).hexdigest()
    else:
        control = read_json(HERE / "recibo-soc-mail-control.json")
        query = next(item for item in control["proposal"]
                     ["next_queries"] if item["tool"] != "read_mail")
        proposal = {
            "case_id": fixture["case_id"],
            "site_id": fixture["site_id"],
            "tool": query["tool"],
            "cited_ids": ["P-06"],
            "question": "Did CHG-02 include acct-02 and RULE-42?",
            "expected_discriminator": "Recorded change scope",
            "stop_condition": "Change scope cannot be recovered",
        }
        model_id = "offline-fixture-no-model"
        source_sha = hashlib.sha256(
            (HERE / "recibo-soc-mail-control.json").read_bytes()
        ).hexdigest()
    if replies["case_id"] != fixture["case_id"]:
        raise ValueError("read fixture case mismatch")
    if replies["site_id"] != fixture["site_id"]:
        raise ValueError("read fixture site mismatch")
    fact = replies["responses"][proposal["tool"]]
    if fact["site_id"] != fixture["site_id"]:
        raise ValueError("read result outside case site")
    event = next(item for item in fixture["evidence"]
                 if item["id"] == fact["event_id"])
    fields = ("auth_method", "device_posture") if (
        proposal["tool"] == "read_identity"
    ) else ("rule_in_scope", "mailbox_in_scope")
    novel = [key for key in fields if key in fact and key not in event]
    next_step = (
        "Ask authenticated owner about D-04; keep mail gap open"
        if proposal["tool"] == "read_identity" else
        "Ask change owner about RULE-42; keep mail gap open"
    )
    result = {
        "case_id": fixture["case_id"],
        "site_id": fixture["site_id"],
        "selection_source": args.source,
        "model_id": model_id,
        "source_sha256": source_sha,
        "tool": proposal["tool"],
        "cited_ids": proposal["cited_ids"],
        "question": proposal["question"],
        "stop_condition": proposal["stop_condition"],
        "fact": fact,
        "fact_sha256": digest(fact),
        "new_fields": novel,
        "read_count": 1,
        "simulated_next_step": next_step,
        "simulation": True,
        "human_approval": False,
        "case_closed": False,
    }
    db = connect(args.db)
    try:
        verify_chain(db)
        case = require(db, "case")
        if (case["case_id"] != fixture["case_id"]
                or case["site"] != fixture["site_id"]
                or case["version"] != 2):
            raise ValueError("next read needs current mail case")
        if last(db, "next_read") is not None:
            raise ValueError("one remaining read already consumed")
        emit(db, "next_read", "simulated_observation", **result)
        if args.output:
            row = db.execute(
                "SELECT body, sha256 FROM receipts "
                "ORDER BY seq DESC LIMIT 1"
            ).fetchone()
            saved = {**json.loads(row[0]),
                     "receipt_sha256": row[1]}
            args.output.write_text(
                json.dumps(saved, ensure_ascii=False, indent=2)
                + "\n", encoding="utf-8")
    finally:
        db.close()


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, IndexError, OSError,
            json.JSONDecodeError) as error:
        print(json.dumps({"status": "rejected", "reason": str(error)}),
              file=sys.stderr)
        raise SystemExit(2)
