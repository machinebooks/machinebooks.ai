import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "caso-d44"))

def load(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

D44 = load("d44_proposals", "caso-d44/propuesta_ia_d44.py")
I13 = load("i13_investigation", "caso-ia/investigacion_ia.py")

class AIReceiptTests(unittest.TestCase):
    def test_d44_existing_receipt_blocks_before_model(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder)
            original = output / "receipt.json"
            original.write_text("preserve", encoding="utf-8")
            with patch.object(D44, "call_model") as call:
                with self.assertRaisesRegex(ValueError, "already exists"):
                    D44.propose(ROOT / "caso-d44", output)
                call.assert_not_called()
            self.assertEqual(original.read_text(), "preserve")

    def test_d44_truncated_model_answer_blocked(self):
        envelope = {"choices": [{"finish_reason": "length", "message": {"content": "{}"}}]}
        with patch.dict(os.environ, {"FORENSIC_AI_ENDPOINT": "http://127.0.0.1:1234/v1/chat/completions", "FORENSIC_AI_MODEL": "test-double-not-ai"}):
            with patch.object(D44.urllib.request, "urlopen", return_value=io.BytesIO(json.dumps(envelope).encode())):
                with self.assertRaisesRegex(ValueError, "incomplete"):
                    D44.call_model([])

    def test_i13_truncated_model_answer_blocked(self):
        envelope = {"choices": [{"finish_reason": "length", "message": {"content": "{}"}}]}
        with patch.dict(os.environ, {"FORENSIC_AI_ENDPOINT": "http://127.0.0.1:1234/v1/chat/completions", "FORENSIC_AI_MODEL": "test-double-not-ai"}):
            with patch.object(I13.urllib.request, "urlopen", return_value=io.BytesIO(json.dumps(envelope).encode())):
                with self.assertRaisesRegex(ValueError, "incomplete"):
                    I13.model_candidate([])

    def test_i13_manifest_outside_workdir_rejected_before_read(self):
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            (work / "manifest.json").write_text(json.dumps({"case_id": "I-13", "file": "../absent.json"}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "unexpected manifest"):
                I13.load_verified(work)

    def test_i13_changed_timeline_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            I13.prepare(work)
            (work / "timeline.json").write_text("[]", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "timeline hash"):
                I13.load_verified(work)

    def test_i13_source_copy_never_overwrites_changed_input(self):
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            I13.prepare(work)
            (work / "entradas.json").write_text("changed", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "existing copy differs"):
                I13.prepare(work)
            self.assertEqual((work / "entradas.json").read_text(), "changed")

    def test_i13_fake_event_value_rejected(self):
        records = json.loads(I13.SOURCE.read_text(encoding="utf-8"))["records"]
        answer = I13.local_candidate(records)
        answer["observations"][0]["value"] = "document_transferred"
        with self.assertRaisesRegex(ValueError, "does not match"):
            I13.validate(answer, records)

if __name__ == "__main__":
    unittest.main()
