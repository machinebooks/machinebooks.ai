import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


HERE = Path(__file__).resolve().parent


class WorkshopTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name) / "case.sqlite"
        self.ai = Path(self.temp.name) / "ai.json"
        self.run_ai()

    def run_ai(self):
        result = subprocess.run(
            [sys.executable, str(HERE / "soc_ai_lab.py"),
             str(HERE / "soc-ai-fixture.json"), "--backend",
             "offline", "--output", str(self.ai)],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def stage(self, name, *args, accepted=True):
        result = subprocess.run(
            [sys.executable, str(HERE / "soc_taller.py"),
             name, "--db", str(self.db), *args],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode == 0, accepted,
                         result.stderr)
        return json.loads(result.stdout if accepted else result.stderr)

    def test_case_crosses_all_boundaries(self):
        self.stage("mandate")
        first = self.stage("ingest")
        again = self.stage("ingest")
        self.assertEqual((first["stored"], first["missing_pages"]),
                         (6, ["p2"]))
        self.assertEqual((again["inserted"], again["replayed"]),
                         (0, 6))
        self.assertEqual(self.stage("case")["status"],
                         "open_partial")
        self.assertEqual(self.stage("storm", "--backlog", "9")
                         ["mode"], "manual_review")
        self.assertEqual(self.stage("shift", "--ack-version",
                                    "3", accepted=False)["reason"],
                         "stale shift acknowledgment")
        self.stage("shift", "--ack-version", "4")
        self.assertEqual(self.stage("hunt")["candidate_ids"],
                         ["E-01", "E-02", "E-03"])
        changed = json.loads((HERE / "soc-ai-fixture.json")
                             .read_text(encoding="utf-8"))
        changed["evidence"][2]["host"] = "E-99"
        changed_path = Path(self.temp.name) / "changed.json"
        changed_path.write_text(json.dumps(changed),
                                encoding="utf-8")
        self.assertEqual(self.stage("hunt", "--fixture",
                                    str(changed_path))
                         ["candidate_ids"],
                         ["E-01", "E-02", "E-03"])
        self.assertEqual(self.stage("hunt", "--negative-control")
                         ["candidate_ids"], [])
        self.assertEqual(self.stage("federation", "--site",
                                    "sitio-dos", accepted=False)
                         ["reason"], "cross-site read rejected")
        self.assertEqual(self.stage("triage", "--ai-receipt",
                                    str(self.ai))["status"],
                         "awaiting_human_review")
        self.assertEqual(self.stage("handoff", "--ack-version",
                                    "4", accepted=False)["reason"],
                         "required stage incomplete: review")
        self.assertEqual(self.stage("metrics")["review_pending"],
                         True)
        self.assertEqual(self.stage(
            "review", "--finding", "cited_and_limited",
            "--reviewer", "L1-B", "--reason",
            "A reason", accepted=False,
        )["reason"], "corrected proposal required")
        self.stage("review", "--finding", "cited_and_limited",
                   "--reviewer", "L1-B", "--reason",
                   "Two tentative cited hypotheses; source gap kept",
                   "--corrected-proposal",
                   str(HERE / "soc-offline-reviewed.json"))
        self.stage("triage", "--ai-receipt", str(self.ai))
        self.assertTrue(self.stage("metrics")["review_pending"])
        self.assertEqual(self.stage("handoff", "--ack-version",
                                    "4", accepted=False)["reason"],
                         "latest proposal has no matching review")
        self.stage("review", "--finding", "cited_and_limited",
                   "--reviewer", "L1-B", "--reason",
                   "Rechecked latest proposal and source gap",
                   "--corrected-proposal",
                   str(HERE / "soc-offline-reviewed.json"))
        self.assertEqual(self.stage("handoff", "--ack-version",
                                    "3", accepted=False)["reason"],
                         "stale L2 acknowledgment")
        self.stage("handoff", "--ack-version", "4")
        self.stage("triage", "--ai-receipt", str(self.ai))
        self.assertFalse(self.stage("metrics")["l2_ack"])
        self.assertEqual(self.stage(
            "action", "--approver", "L2-A",
            accepted=False,
        )["reason"], "latest proposal has no matching L2 ack")
        self.stage("review", "--finding", "cited_and_limited",
                   "--reviewer", "L1-B", "--reason",
                   "Rechecked after second L2 acknowledgment",
                   "--corrected-proposal",
                   str(HERE / "soc-offline-reviewed.json"))
        self.assertFalse(self.stage("metrics")["l2_ack"])
        self.stage("handoff", "--ack-version", "4")
        self.assertEqual(self.stage("action", "--approver", "L1-A",
                                    accepted=False)["reason"],
                         "action approver role does not match")
        self.stage("action", "--approver", "L2-A")
        wrong = Path(self.temp.name) / "wrong-effect.json"
        wrong.write_text(json.dumps({
            "request_id": "OTHER", "site_id": "sitio-uno",
            "asset_id": "E-7", "state": "isolated",
            "source": "synthetic_edr",
        }), encoding="utf-8")
        self.assertEqual(self.stage("effect", "--effect-receipt",
                                    str(wrong), accepted=False)["reason"],
                         "effect observation does not match request")
        self.assertEqual(self.stage("effect")["status"],
                         "unverified")
        metrics = self.stage("metrics")
        self.assertEqual(metrics["page_coverage"], "2/3")
        self.assertFalse(metrics["action_verified"])
        self.assertFalse(metrics["case_closed"])
        self.assertTrue(metrics["shift_ack"])
        self.assertTrue(metrics["review_receipt_recorded"])
        self.assertFalse(metrics["review_pending"])
        self.assertEqual(metrics["hunt_candidates"], 3)
        self.assertGreater(self.stage("restore")["receipts"], 0)
        observed = self.stage(
            "effect", "--effect-receipt",
            str(HERE / "soc-effect-observed.json"),
        )
        self.assertEqual(observed["status"],
                         "simulated_verified")
        self.assertTrue(self.stage("metrics")["action_verified"])
        self.assertEqual(self.stage("action", "--approver", "L2-A",
                                    accepted=False)["reason"],
                         "action request already recorded")
        self.stage("triage", "--ai-receipt", str(self.ai))
        self.assertFalse(self.stage("metrics")["action_verified"])
        self.assertEqual(self.stage(
            "effect", "--effect-receipt",
            str(HERE / "soc-effect-observed.json"),
            accepted=False,
        )["reason"], "action context no longer current")

    def test_human_hold_and_tamper_detection(self):
        self.stage("mandate")
        self.stage("ingest")
        self.stage("case")
        self.stage("triage", "--ai-receipt", str(self.ai))
        self.stage("review", "--finding", "unsupported_claim",
                   "--reviewer", "L1-A", "--reason",
                   "Three failures do not establish brute force")
        self.assertEqual(self.stage("handoff", "--ack-version",
                                    "4", accepted=False)["reason"],
                         "required stage incomplete: review")
        db = sqlite3.connect(self.db)
        try:
            db.execute(
                "UPDATE receipts SET body = ? WHERE seq = 1",
                (json.dumps({"stage": "mandate"}),),
            )
            db.commit()
        finally:
            db.close()
        self.assertEqual(self.stage("restore", accepted=False)
                         ["reason"], "receipt chain mismatch")

    def test_saved_model_requires_literal_correction(self):
        self.stage("mandate")
        self.stage("ingest")
        self.stage("case")
        self.stage("storm", "--backlog", "9")
        self.stage("shift", "--ack-version", "4")
        model_receipt = HERE / "recibo-soc-modelo-local-correccion.json"
        self.stage("triage", "--ai-receipt", str(model_receipt))
        review = self.stage(
            "review", "--finding", "cited_and_limited",
            "--reviewer", "L1-B", "--reason",
            "False positive refers to interpretation; missing page cannot rule out activity",
            "--corrected-proposal",
            str(HERE / "soc-modelo-correccion-l1.json"),
        )
        self.assertNotEqual(review["original_proposal_sha256"],
                            review["corrected_proposal_sha256"])
        handoff = self.stage("handoff", "--ack-version", "4")
        self.assertEqual(handoff["corrected_proposal_sha256"],
                         review["corrected_proposal_sha256"])
        self.assertTrue(review["simulation"])

    def test_independent_mail_case_hunt_and_handoff(self):
        fixture = HERE / "soc-mail-fixture.json"
        mail_ai = Path(self.temp.name) / "mail-ai.json"
        run = subprocess.run(
            [sys.executable, str(HERE / "soc_ai_lab.py"),
             str(fixture), "--backend", "offline",
             "--output", str(mail_ai)],
            capture_output=True, text=True,
        )
        self.assertEqual(run.returncode, 0, run.stderr)

        def mail_stage(name, *args, accepted=True):
            return self.stage(name, "--fixture", str(fixture),
                              *args, accepted=accepted)

        self.assertEqual(mail_stage("mandate")["site"],
                         "sitio-dos")
        self.assertEqual(mail_stage("ingest")["missing_pages"],
                         ["p2"])
        self.assertEqual(mail_stage("case")["version"], 2)
        self.assertEqual(mail_stage(
            "federation", "--site", "sitio-uno",
            accepted=False,
        )["reason"], "cross-site read rejected")
        self.assertEqual(mail_stage("hunt")["candidate_ids"],
                         ["P-02", "P-03"])
        self.assertEqual(mail_stage(
            "hunt", "--negative-control",
        )["candidate_ids"], [])
        mail_stage("storm", "--backlog", "8")
        self.assertEqual(mail_stage(
            "shift", "--ack-version", "1", accepted=False,
        )["reason"], "stale shift acknowledgment")
        mail_stage("shift", "--ack-version", "2")
        mail_stage("triage", "--ai-receipt", str(mail_ai))
        mail_stage("review", "--finding", "unsupported_claim",
                   "--reviewer", "L1-B", "--reason",
                   "Offline proposal is not a verified model finding")
        self.assertEqual(mail_stage(
            "handoff", "--ack-version", "2",
            accepted=False,
        )["reason"], "required stage incomplete: review")
        mail_stage("triage", "--ai-receipt", str(mail_ai))
        review = mail_stage(
            "review", "--finding", "cited_and_limited",
            "--reviewer", "L1-B", "--reason",
            "Simulated editorial correction; actor unknown",
            "--corrected-proposal",
            str(HERE / "soc-mail-reviewed.json"),
        )
        self.assertTrue(review["simulation"])
        handoff = mail_stage("handoff", "--ack-version", "2")
        self.assertEqual(handoff["corrected_proposal_sha256"],
                         review["corrected_proposal_sha256"])
        self.assertEqual(mail_stage(
            "action", "--approver", "L1-B", accepted=False,
        )["reason"], "action approver role does not match")
        mail_stage("action", "--approver", "L2-A")
        self.assertEqual(mail_stage("effect")["status"],
                         "unverified")
        old_observation = json.loads((HERE / "soc-mail-observed.json")
                                     .read_text(encoding="utf-8"))
        old_observation["observed_utc"] = "2026-10-12T08:29:00Z"
        old_path = Path(self.temp.name) / "old-mail-effect.json"
        old_path.write_text(json.dumps(old_observation),
                            encoding="utf-8")
        self.assertEqual(mail_stage(
            "effect", "--effect-receipt", str(old_path),
            accepted=False,
        )["reason"], "effect observation predates request")
        receipt = mail_stage(
            "effect", "--effect-receipt",
            str(HERE / "soc-mail-observed.json"),
        )
        self.assertEqual(receipt["status"],
                         "simulated_verified")
        metrics = mail_stage("metrics")
        self.assertEqual(metrics["page_coverage"], "2/3")
        self.assertEqual(metrics["hunt_candidates"], 2)
        self.assertTrue(metrics["l2_ack"])
        self.assertTrue(metrics["action_verified"])
        self.assertFalse(metrics["case_closed"])

    def test_saved_mail_model_needs_editorial_correction(self):
        fixture = HERE / "soc-mail-fixture.json"

        def mail_stage(name, *args, accepted=True):
            return self.stage(name, "--fixture", str(fixture),
                              *args, accepted=accepted)

        mail_stage("mandate")
        mail_stage("ingest")
        mail_stage("case")
        mail_stage("storm", "--backlog", "8")
        mail_stage("shift", "--ack-version", "2")
        rejected = mail_stage(
            "triage", "--ai-receipt",
            str(HERE / "recibo-soc-mail-modelo-local.json"),
            accepted=False,
        )
        self.assertEqual(rejected["reason"],
                         "model output rejected")
        original = mail_stage(
            "triage", "--ai-receipt",
            str(HERE / "recibo-soc-mail-modelo-local-revisado.json"),
        )
        self.assertEqual(original["status"],
                         "awaiting_human_review")
        review = mail_stage(
            "review", "--finding", "cited_and_limited",
            "--reviewer", "L1-B", "--reason",
            "Editorial simulation: same actor is unproved",
            "--corrected-proposal",
            str(HERE / "soc-mail-modelo-correccion-editorial.json"),
        )
        self.assertTrue(review["simulation"])
        self.assertEqual(review["original_proposal_sha256"],
                         original["proposal_sha256"])
        self.assertNotEqual(review["original_proposal_sha256"],
                            review["corrected_proposal_sha256"])
        handoff = mail_stage("handoff", "--ack-version", "2")
        self.assertEqual(handoff["corrected_proposal_sha256"],
                         review["corrected_proposal_sha256"])


if __name__ == "__main__":
    unittest.main()
