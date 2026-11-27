import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


HERE = Path(__file__).resolve().parent


class NextReadTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

    def prepare(self, name):
        db = Path(self.temp.name) / (name + ".sqlite")
        for stage in ("mandate", "ingest", "case", "hunt"):
            result = subprocess.run(
                [sys.executable, str(HERE / "soc_taller.py"),
                 stage, "--fixture",
                 str(HERE / "soc-mail-fixture.json"),
                 "--db", str(db)],
                capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
        return db

    def run_read(self, db, source, raw=None, accepted=True):
        command = [sys.executable,
                   str(HERE / "soc_mail_next_read.py"),
                   "--source", source, "--db", str(db)]
        if raw:
            command += ["--raw", str(raw)]
        result = subprocess.run(
            command, capture_output=True, text=True,
        )
        self.assertEqual(result.returncode == 0, accepted,
                         result.stderr)
        return json.loads(result.stdout if accepted else
                          result.stderr)

    def test_model_read_adds_distinct_bounded_fact(self):
        db = self.prepare("model")
        first = self.run_read(
            db, "model",
            HERE / "recibo-soc-mail-next-read-raw.json",
            accepted=False,
        )
        self.assertIn("stop_condition", first["reason"])
        second = self.run_read(
            db, "model",
            HERE / "recibo-soc-mail-next-read-raw-revised.json",
            accepted=False,
        )
        self.assertIn("known P-02", second["reason"])
        chosen = self.run_read(
            db, "model",
            HERE / "recibo-soc-mail-next-read-raw-third.json",
        )
        self.assertEqual(chosen["tool"], "read_identity")
        self.assertEqual(chosen["fact"]["fact_id"],
                         "ID-CTX-02")
        self.assertEqual(chosen["new_fields"],
                         ["auth_method", "device_posture"])
        self.assertFalse(chosen["human_approval"])
        self.assertFalse(chosen["case_closed"])
        repeated = self.run_read(
            db, "model",
            HERE / "recibo-soc-mail-next-read-raw-third.json",
            accepted=False,
        )
        self.assertEqual(repeated["reason"],
                         "one remaining read already consumed")

    def test_baseline_chooses_different_useful_read(self):
        db = self.prepare("baseline")
        result = self.run_read(db, "baseline")
        self.assertEqual(result["tool"], "read_change")
        self.assertEqual(result["fact"]["fact_id"],
                         "CHG-CTX-02")
        self.assertEqual(result["new_fields"],
                         ["rule_in_scope", "mailbox_in_scope"])
        self.assertEqual(result["read_count"], 1)
        self.assertTrue(result["simulation"])

    def test_cross_site_model_choice_is_denied(self):
        db = self.prepare("scope")
        raw = json.loads((HERE /
                          "recibo-soc-mail-next-read-raw-third.json")
                         .read_text(encoding="utf-8"))
        proposal = json.loads(
            raw["raw_response"]["choices"][0]["message"]
            ["content"]
        )
        proposal["site_id"] = "sitio-uno"
        raw["raw_response"]["choices"][0]["message"][
            "content"] = json.dumps(proposal)
        path = Path(self.temp.name) / "cross-site.json"
        path.write_text(json.dumps(raw), encoding="utf-8")
        denied = self.run_read(db, "model", path,
                               accepted=False)
        self.assertEqual(denied["reason"],
                         "case or site mismatch")

    def test_non_object_and_non_string_citation_are_denied(self):
        db = self.prepare("malformed")
        raw = json.loads((HERE /
                          "recibo-soc-mail-next-read-raw-third.json")
                         .read_text(encoding="utf-8"))
        content = raw["raw_response"]["choices"][0]["message"]
        proposal = json.loads(content["content"])
        for name, value, expected in (
            ("non-object", [proposal], "must be an object"),
            ("non-string-citation", {
                **proposal,
                "cited_ids": [{"id": "P-02"}],
            }, "missing or invented citations"),
        ):
            content["content"] = json.dumps(value)
            path = Path(self.temp.name) / (name + ".json")
            path.write_text(json.dumps(raw), encoding="utf-8")
            denied = self.run_read(db, "model", path,
                                   accepted=False)
            self.assertIn(expected, denied["reason"])


if __name__ == "__main__":
    unittest.main()
