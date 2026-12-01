"""Early formal run envelope checks; historical standalone mode is unchanged."""
import unittest
from validation_scripts.stage_artifact_contract_check import formal_run_binding_findings


class FormalStageRunBindingTest(unittest.TestCase):
    def setUp(self):
        self.lock = {'run_id':'RUN_123', 'base_main_commit_sha':'a'*40, 'base_full_blob_sha':'b'*40}
        self.payload = dict(self.lock, stage='0.4')

    def test_exact_binding(self):
        self.assertEqual(formal_run_binding_findings(self.payload, '0.4', self.lock), [])

    def test_missing_run_id(self):
        del self.payload['run_id']
        self.assertEqual([x['field'] for x in formal_run_binding_findings(self.payload, '0.4', self.lock)], ['run_id'])

    def test_wrong_stage_and_stale_baseline(self):
        self.payload.update(stage='0.3R',base_full_blob_sha='c'*40)
        self.assertEqual([x['field'] for x in formal_run_binding_findings(self.payload, '0.4', self.lock)], ['stage','base_full_blob_sha'])

    def test_invalid_lock_cannot_self_certify(self):
        self.lock['base_main_commit_sha']='placeholder'; self.payload.update(self.lock)
        self.assertEqual([x['field'] for x in formal_run_binding_findings(self.payload, '0.4', self.lock)], ['base_main_commit_sha'])


if __name__ == '__main__':
    unittest.main()
