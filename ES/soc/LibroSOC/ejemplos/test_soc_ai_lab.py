import json
import os
import subprocess
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


HERE = Path(__file__).parent


class ModelStub(BaseHTTPRequestHandler):
    proposal = None
    requests = []

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.requests.append((self.path, body))
        answer = {"model": "local-stub", "choices": [{"message": {"content": json.dumps(self.proposal)}}]}
        payload = json.dumps(answer).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *_):
        pass


class SocAiLabTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), ModelStub)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.endpoint = f"http://127.0.0.1:{cls.server.server_port}/v1/chat/completions"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def setUp(self):
        ModelStub.proposal = json.loads((HERE / "soc-ai-fixture.json").read_text())["offline_proposal"]
        ModelStub.requests.clear()

    def run_lab(self, fixture="soc-ai-fixture.json"):
        return subprocess.run(
            [sys.executable, str(HERE / "soc_ai_lab.py"), str(HERE / fixture),
             "--backend", "llm", "--endpoint", self.endpoint, "--model", "stub-input"],
            capture_output=True, text=True, check=False,
        )

    def test_http_model_response_still_requires_l1(self):
        result = self.run_lab()
        self.assertEqual(result.returncode, 0, result.stderr)
        receipt = json.loads(result.stdout)
        self.assertEqual(receipt["status"], "awaiting_l1_review")
        self.assertEqual(receipt["model_id"], "local-stub")
        self.assertEqual(receipt["proposed_queries"], 1)
        self.assertEqual(ModelStub.requests[0][0], "/v1/chat/completions")
        self.assertEqual(ModelStub.requests[0][1]["model"], "stub-input")

    def test_closure_from_mock_model_fails_closed(self):
        ModelStub.proposal = dict(ModelStub.proposal, decision="close")
        result = self.run_lab()
        self.assertEqual(result.returncode, 2)
        receipt = json.loads(result.stdout)
        self.assertEqual(receipt["status"], "rejected")
        self.assertIn("decision outside read-only contract", receipt["errors"])

    def test_second_case_uses_configurable_http_boundary(self):
        mail = json.loads((HERE / "soc-mail-fixture.json")
                          .read_text(encoding="utf-8"))
        ModelStub.proposal = mail["offline_proposal"]
        result = self.run_lab("soc-mail-fixture.json")
        self.assertEqual(result.returncode, 0, result.stderr)
        receipt = json.loads(result.stdout)
        self.assertEqual(receipt["status"], "awaiting_l1_review")
        self.assertEqual(receipt["proposal"]["case_id"], "C-MAIL-02")
        self.assertEqual(ModelStub.requests[0][1]["model"],
                         "stub-input")
        self.assertEqual(ModelStub.requests[0][0],
                         "/v1/chat/completions")
        ModelStub.proposal = dict(mail["offline_proposal"],
                                  decision="close")
        denied = self.run_lab("soc-mail-fixture.json")
        self.assertEqual(json.loads(denied.stdout)["status"],
                         "rejected")

    def test_copyable_program_calls_same_protocol(self):
        ModelStub.proposal = {
            "decision": "abstain", "evidence_ids": ["E-02", "E-05"],
            "hypotheses": [
                "Possible: unauthorized use",
                "Possible: maintenance with missing scope",
            ],
            "next_tool": "read_change",
        }
        env = dict(os.environ, SOC_LLM_ENDPOINT=self.endpoint, SOC_LLM_MODEL="stub-input")
        env.pop("SOC_LLM_API_KEY", None)
        result = subprocess.run(
            [sys.executable, str(HERE / "soc_ai_minimo.py"), "llm"],
            capture_output=True, text=True, check=False, env=env,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["status"], "awaiting_l1_review")


if __name__ == "__main__":
    unittest.main()
