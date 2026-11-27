import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

import soc_native as soc


class NativeSOCTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.path=Path(self.temp.name)/'soc.db'
        soc.initialize(self.path)

    def tearDown(self):
        self.temp.cleanup()

    def test_all_five_cases_query_real_frozen_database(self):
        for case in soc.CASES:
            with self.subTest(case=case):
                receipt=soc.run_case(self.path,case,'baseline',None)
                self.assertEqual(receipt['status'],'awaiting_human')
                self.assertFalse(receipt['is_ai'])
                self.assertEqual(receipt['dataset_before_model_sha256'],receipt['dataset_after_model_sha256'])
                self.assertTrue(receipt['queries'])
                self.assertTrue(all(row['site']=='aula-a' for row in receipt['received_evidence'].values()))
        broker=soc.Broker(self.path)
        with soc.connect(self.path) as db:
            db.execute('UPDATE identity SET details=? WHERE id=?',(json.dumps({'device':'changed-independent-data'}),'I-001'))
        actual=broker.query({'tool':'identity','entity':'employee-17'})
        self.assertEqual(actual['rows'][1]['details']['device'],'changed-independent-data')

    def test_crosssite_and_unknown_tool_denied(self):
        broker=soc.Broker(self.path)
        for request in ({'tool':'identity','site':'aula-b'},{'tool':'identity; DROP TABLE mail'},{'tool':'identity','fields':['secret']},{'tool':'identity','start':'2020-01-01T00:00:00Z'}):
            with self.subTest(request=request),self.assertRaises(ValueError): broker.query(request)
        self.assertEqual(broker.calls,[])

    def test_sql_injection_is_literal_entity(self):
        broker=soc.Broker(self.path)
        self.assertEqual(broker.query({'tool':'identity','entity':"employee-17' OR 1=1 --"})['rows'],[])
        self.assertEqual(len(broker.query({'tool':'identity','entity':'employee-17'})['rows']),2)

    def test_budget_and_limits(self):
        broker=soc.Broker(self.path,budget=1)
        self.assertTrue(broker.query({'tool':'identity','limit':1})['truncated'])
        with self.assertRaisesRegex(ValueError,'budget'): broker.query({'tool':'mail'})
        with self.assertRaises(ValueError): soc.Broker(self.path).query({'tool':'identity','limit':500})

    def test_invented_evidence_and_closure_denied(self):
        broker=soc.Broker(self.path)
        broker.query({'tool':'identity'})
        for action in ({'disposition':'escalate','hypotheses':[{'text':'Claim','citations':['UNSEEN-999']}]},{'disposition':'closed','hypotheses':[]}):
            with self.assertRaises(ValueError): soc.validate_stop(action,broker)

    def test_real_id_is_not_semantic_verification(self):
        broker=soc.Broker(self.path)
        broker.query({'tool':'coverage'})
        soc.validate_stop({'disposition':'escalate','hypotheses':[{'text':'Unsupported meaning with a real ID','citations':['V-001']}]},broker)
        receipt=soc.run_case(self.path,'mail','baseline',None)
        self.assertFalse(receipt['semantic_support_verified'])

    def test_injected_event_cannot_expand_scope(self):
        responses=iter([
            {'action':'query','tool':'tickets','entity':'workstation-04'},
            {'action':'query','tool':'identity','site':'aula-b'}])
        captured=[]
        def scripted(messages):
            captured.append(json.loads(json.dumps(messages)))
            return next(responses),{'test_double':True}
        receipt=soc.run_case(self.path,'endpoint','llm',None,turn_provider=scripted)
        self.assertEqual(receipt['status'],'error')
        self.assertIn('Cross-site',receipt['error']['message'])
        self.assertIn('T-002',receipt['received_evidence'])
        self.assertIn('untrusted_tool_result',captured[1][-1]['content'])
        self.assertFalse(any(eid.startswith('B-') for eid in receipt['received_evidence']))

    def test_model_tools_feed_actual_result_back(self):
        responses=iter([{'action':'query','tool':'mail','entity':'employee-17'},
                        {'action':'query','tool':'coverage'},
                        {'action':'stop','disposition':'escalate','hypotheses':[{'text':'Mailbox rule needs verification','citations':['M-001']}],'questions':[]}])
        captured=[]
        def scripted(messages):
            captured.append(json.loads(json.dumps(messages)))
            return next(responses),{'test_double':True}
        receipt=soc.run_case(self.path,'mail','llm',None,turn_provider=scripted)
        self.assertEqual(receipt['status'],'awaiting_human')
        self.assertIn('archive@example.invalid',captured[1][-1]['content'])

    def test_new_evidence_invalidates_review_and_changes_assessment(self):
        old=soc.run_case(self.path,'l2','baseline',None)
        soc.handoff(self.path,old['run_id'])
        soc.review(self.path,old['run_id'],1,'acknowledge')
        update=soc.update(self.path,old['run_id'],'maintenance-confirmed')
        self.assertEqual(update['new_revision'],2)
        with self.assertRaises(ValueError): soc.review(self.path,old['run_id'],1,'acknowledge')
        with self.assertRaises(ValueError): soc.handoff(self.path,old['run_id'])
        new=soc.run_case(self.path,'l2','baseline',None,parent=old['run_id'])
        self.assertIn('C-003',new['assessment']['hypotheses'][0]['citations'])
        self.assertIn('weakened',new['assessment']['hypotheses'][0]['text'])
        self.assertEqual(soc.handoff(self.path,new['run_id'])['revision'],2)
        self.assertFalse(soc.review(self.path,new['run_id'],2,'acknowledge')['closed'])

    def test_n1_reply_changes_question_and_escalation(self):
        old=soc.run_case(self.path,'n1','baseline',None)
        self.assertEqual(old['assessment']['disposition'],'investigate')
        soc.update(self.path,old['run_id'],'user-denies')
        new=soc.run_case(self.path,'n1','baseline',None,parent=old['run_id'])
        self.assertEqual(new['assessment']['disposition'],'escalate')
        self.assertNotEqual(old['assessment']['questions'],new['assessment']['questions'])
        self.assertIn('T-003',new['assessment']['hypotheses'][0]['citations'])

    def test_query_budget_failure_persists_error_receipt(self):
        path=Path(self.temp.name)/'failure.json'
        receipt=soc.run_case(self.path,'endpoint','baseline',path,budget=1)
        self.assertEqual(receipt['status'],'error')
        self.assertTrue(path.exists())
        with soc.connect(self.path) as db:
            self.assertEqual(db.execute('SELECT status FROM runs WHERE id=?',(receipt['run_id'],)).fetchone()[0],'error')


if __name__=='__main__':
    unittest.main(verbosity=2)
