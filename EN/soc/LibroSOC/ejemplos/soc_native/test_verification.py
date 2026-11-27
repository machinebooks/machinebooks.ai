from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import io
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import soc_native as soc
from verify_claims import verify
from generacion.verify_generated_corrected import verify as generated_verify
from soc_assisted import assisted


@contextmanager
def provider(finish_reason, content=None):
    captured = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            captured.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
            body = json.dumps({'model': 'transport-test-only', 'choices': [
                {'finish_reason': finish_reason,
                 'message': {'content': json.dumps({'action': 'query', 'tool': 'mail'}) if content is None else content}}]}).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = HTTPServer(('127.0.0.1', 0), Handler)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        with patch.dict(os.environ, {'SOC_LLM_URL': f'http://127.0.0.1:{server.server_port}/v1/chat/completions',
                                     'SOC_LLM_MODEL': 'transport-test-only'}):
            yield captured
    finally:
        server.shutdown()
        worker.join()
        server.server_close()


class VerificationTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / 'soc.db'
        soc.initialize(self.db)
        self.receipt = soc.run_case(self.db, 'mail', 'baseline', None)

    def tearDown(self):
        self.temp.cleanup()

    def test_independent_atomic_claims_and_negatives(self):
        base = Path(__file__).parent
        good = verify(self.receipt, json.loads((base / 'claims-mail.json').read_text()))
        bad = verify(self.receipt, json.loads((base / 'claims-mail-negative.json').read_text()))
        self.assertEqual((good['passed'], good['total']), (4, 4))
        self.assertEqual((bad['passed'], bad['total']), (0, 5))

    def test_mutation_exposes_wrong_claim_without_changing_oracle(self):
        self.receipt['received_evidence']['C-001']['details']['forward_rule_authorized'] = True
        claim = {'id': 'C-001', 'path': ['details', 'forward_rule_authorized'], 'equals': False}
        self.assertFalse(verify(self.receipt, [claim])['all_supported'])

    def test_empty_claims_do_not_pass(self):
        self.assertFalse(verify(self.receipt, [])['all_supported'])

    def test_real_http_transport_preserves_contract(self):
        with provider('stop') as captured:
            action, receipt = soc.llm_turn([{'role': 'user', 'content': 'synthetic transport test'}])
        self.assertEqual(action, {'action': 'query', 'tool': 'mail'})
        self.assertEqual(captured[0]['model'], 'transport-test-only')
        self.assertEqual(receipt['model_returned'], 'transport-test-only')

    def test_valid_json_with_truncated_generation_is_rejected(self):
        with provider('length'), self.assertRaisesRegex(ValueError, 'Incomplete'):
            soc.llm_turn([{'role': 'user', 'content': 'synthetic transport test'}])

    def test_empty_final_content_rejected_without_reading_reasoning(self):
        with provider('stop', content=''), self.assertRaisesRegex(ValueError, 'Empty final'):
            soc.llm_turn([{'role': 'user', 'content': 'synthetic transport test'}])

    def test_request_receipt_is_frozen_before_future_turns(self):
        messages = [{'role': 'user', 'content': 'first turn'}]
        with provider('stop'):
            action, receipt = soc.llm_turn(messages)
        messages.append({'role': 'assistant', 'content': json.dumps(action)})
        self.assertEqual(len(receipt['request']['messages']), 1)

    def test_remote_plaintext_endpoint_denied_before_network(self):
        with patch.dict(os.environ, {'SOC_LLM_URL': 'http://example.invalid/v1/chat/completions'}):
            with self.assertRaisesRegex(ValueError, 'HTTPS'):
                soc.llm_turn([])

    def test_nested_values_rejected_as_nonatomic(self):
        claim = {'id': 'I-001', 'path': ['details'], 'equals': self.receipt['received_evidence']['I-001']['details']}
        self.assertFalse(verify(self.receipt, [claim])['all_supported'])

    def test_malformed_identifier_is_rejected_without_lookup(self):
        claim = {'id': [], 'path': ['details'], 'equals': True}
        self.assertFalse(verify(self.receipt, [claim])['all_supported'])

    def test_model_generated_repair_passes_reserved_contract_cases(self):
        base = Path(__file__).parent
        self.assertEqual(generated_verify(self.receipt, json.loads((base / 'claims-mail.json').read_text()))['passed'], 4)
        self.assertEqual(generated_verify(self.receipt, json.loads((base / 'claims-mail-negative.json').read_text()))['passed'], 0)
        for path in ([], ['details']):
            expected = self.receipt['received_evidence']['I-001'] if not path else self.receipt['received_evidence']['I-001']['details']
            self.assertFalse(generated_verify(self.receipt, [{'id':'I-001','path':path,'equals':expected}])['all_supported'])
        self.assertFalse(generated_verify(self.receipt, [])['all_supported'])

    def test_querying_empty_coverage_does_not_satisfy_guard(self):
        broker = soc.Broker(self.db, required_coverage='V-001')
        broker.query({'tool': 'identity'})
        broker.query({'tool': 'coverage', 'entity': 'not-a-coverage-entity'})
        action = {'disposition': 'investigate', 'hypotheses': [{'text': 'Tentative', 'citations': ['I-001']}], 'questions': []}
        with self.assertRaisesRegex(ValueError, 'coverage'):
            soc.validate_stop(action, broker)
        broker.query({'tool': 'coverage', 'entity': 'identity'})
        soc.validate_stop(action, broker)

    def test_assisted_mode_preserves_human_selected_sql_and_new_evidence(self):
        previous = Path(self.temp.name) / 'previous.json'
        initial = soc.run_case(self.db, 'l2', 'baseline', previous)
        soc.update(self.db, initial['run_id'], 'maintenance-confirmed')
        answer = {'observations':[{'text':'Specific synthetic authorization received','citations':['C-003']}],
                  'weakened_hypothesis':'Unapproved forwarding', 'remaining_unknowns':['Approval authenticity'],
                  'next_check':'Verify source independently', 'closed':False}
        payload = {'model':'scripted-test-only','choices':[{'finish_reason':'stop','message':{'content':json.dumps(answer)}}]}
        with patch.dict(os.environ, {'SOC_LLM_MODEL':'scripted-test-only'}), patch('urllib.request.urlopen', return_value=io.BytesIO(json.dumps(payload).encode())):
            result = assisted(self.db, previous, Path(self.temp.name) / 'assisted.json')
        self.assertEqual(result['status'], 'awaiting_human_semantic_review')
        self.assertFalse(result['is_autonomous_investigation'])
        self.assertIn('C-003', result['received_evidence'])
        self.assertEqual(len(result['queries']), 4)

    def test_assisted_mode_rejects_unread_citation(self):
        previous = Path(self.temp.name) / 'previous.json'
        previous.write_text(json.dumps(self.receipt))
        answer = {'observations':[{'text':'Invented','citations':['UNSEEN-999']}], 'closed':False}
        payload = {'choices':[{'finish_reason':'stop','message':{'content':json.dumps(answer)}}]}
        with patch.dict(os.environ, {'SOC_LLM_MODEL':'scripted-test-only'}), patch('urllib.request.urlopen', return_value=io.BytesIO(json.dumps(payload).encode())):
            result = assisted(self.db, previous, Path(self.temp.name) / 'rejected.json')
        self.assertEqual(result['status'], 'error')
        self.assertIn('Unread', result['error']['message'])

    def test_assisted_receipt_cannot_be_overwritten_or_trigger_model_call(self):
        output = Path(self.temp.name) / 'existing.json'
        output.write_text('preserved receipt')
        with patch('urllib.request.urlopen') as provider:
            with self.assertRaisesRegex(ValueError, 'already exists'):
                assisted(self.db, 'unused-previous.json', output)
        provider.assert_not_called()
        self.assertEqual(output.read_text(), 'preserved receipt')


if __name__ == '__main__':
    unittest.main(verbosity=2)
