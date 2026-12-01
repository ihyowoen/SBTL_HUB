"""Per-candidate handoff regression tests; receipts here are synthetic fixtures."""
import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from validation_scripts.editorial_handoff_check import audit, sha, FIELDS, B_CHECKS


class EditorialHandoffTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.a = Path(self.tmp.name) / 'author'
        self.c = Path(self.tmp.name) / 'review'
        self.a.mkdir(); self.c.mkdir()
        self.spec = {'spec_id': 'S1'}
        self.sources = [{'source_id':'E1','source_url':'https://example.org/source'}]
        self.recommendation = {'route':'new_card','target_kind':'none','target_id':None,'new_fact':'new fact','reason':'distinct event','baseline_comparison_ref':'comparison.json'}
        self.r = {'spec_id':'S1','researcher_id':'researcher','sources':self.sources,'claim_catalogue':[{'claim_id':'Q1','fact':'Source fact','scope':'as reported','source_ids':['E1']}], 'editorial_recommendation':self.recommendation}
        self.draft = {k:'확인' for k in FIELDS}
        self.claims = [{'claim_id':k,'field':k,'start':0,'end':2,'text':'확인','text_sha256':hashlib.sha256('확인'.encode()).hexdigest(),'source_ids':['E1'],'research_claim_ids':['Q1'],'evidence_locators':[{'source_id':'E1','source_url':self.sources[0]['source_url'],'locator':'paragraph 1'}]} for k in FIELDS]
        self.w = {'spec_id':'S1','writer_id':'writer','author_execution_id':'author','draft':self.draft,'claims':self.claims,'editorial_recommendation':self.recommendation}
        self.b = {'stage':'B','run_id':'run','base_main_commit_sha':'main','base_full_blob_sha':'full','strict_passed_spec':[self.spec],'draft_cards':[dict(self.draft,source_spec_id='S1',fact_sources=self.sources)]}
        self.write_author()

    def write(self, folder, name, value):
        path = folder / name; path.write_text(json.dumps(value,ensure_ascii=False),encoding='utf-8'); return sha(path)

    def write_author(self):
        sh = self.write(self.a,'selection_spec.json',self.spec)
        rh = self.write(self.a,'research.json',self.r)
        self.w['research_sha256'] = rh
        wh = self.write(self.a,'writing.json',self.w)
        bh = self.write(self.a,'stage_b.partition.json',self.b)
        self.hashes = {'stage_b_file_sha256':bh,'writing_file_sha256':wh,'research_file_sha256':rh}
        self.write(self.a,'checks.json',{'selection_sha256':sh,'research_sha256':rh,'writing_sha256':wh,'stage_b_sha256':bh,'validators':[{'validator':k,'subject_sha256':bh,'exit_code':0} for k in sorted(B_CHECKS)]})

    def write_review(self, reviewer='reviewer'):
        pre = self.write(self.c,'source_first.json',{'assessment':'read source before draft'})
        decision = {'spec_id':'S1','reviewer':reviewer,'outcome':'accepted_fact_safe','source_first_precheck':{'path':'source_first.json','sha256':pre}}
        dh = self.write(self.c,'decision.json',decision)
        card = copy.deepcopy(self.b['draft_cards'][0])
        c = dict({k:self.b[k] for k in ('run_id','base_main_commit_sha','base_full_blob_sha')},stage='C',reviewer=reviewer,reviewer_separate_from_B_authors=True,input_artifact_refs=self.hashes,accepted_fact_safe=[card],independent_decision_binding={'decision':{'sha256':dh}})
        ch = self.write(self.c,'stage_c.partition.json',c)
        def receipts(keys, subject, prefix):
            out = []
            for i,key in enumerate(sorted(keys)):
                name = f'{prefix}{i}.log'; path=self.c/name;path.write_text('fixture',encoding='utf-8')
                out.append({'validator':key,'subject_sha256':subject,'exit_code':0,'log':{'path':name,'sha256':sha(path)}})
            return out
        self.write(self.c,'native_receipt.json',{'spec_id':'S1','reviewer':reviewer,'outcome':'accepted_fact_safe','input_binding':self.hashes,'C':{'sha256':ch},'B_checks':receipts(B_CHECKS,self.hashes['stage_b_file_sha256'],'b'),'C_checks':receipts(B_CHECKS-{'stage_b_evidence_gate.py'},ch,'c')})

    def test_exact_b_c_binding(self):
        self.write_review()
        result = audit(self.a,self.c)
        self.assertEqual(result['status'],'PASS_HANDOFF_BINDING_ONLY')
        self.assertFalse(result['publication_authorized'])

    def test_copy_drift_blocks(self):
        self.b['draft_cards'][0]['title']='changed'; self.write_author()
        with self.assertRaisesRegex(ValueError,'visible copy mismatch'): audit(self.a)

    def test_claim_gap_blocks(self):
        self.claims.pop(); self.write_author()
        with self.assertRaisesRegex(ValueError,'coverage incomplete'): audit(self.a)

    def test_research_scope_blocks(self):
        self.claims[0]['research_claim_ids']=['missing']; self.write_author()
        with self.assertRaisesRegex(ValueError,'not bound to research'): audit(self.a)

    def test_same_writer_reviewer_blocks(self):
        self.write_review('writer')
        with self.assertRaisesRegex(ValueError,'independence declaration'): audit(self.a,self.c)

    def test_changed_evidence_stales_C_even_when_visible_copy_same(self):
        self.write_review(); self.sources[0]['read_scope']='changed evidence'; self.write_author()
        with self.assertRaisesRegex(ValueError,'C input hash mismatch'): audit(self.a,self.c)

    def test_log_drift_blocks(self):
        self.write_review(); (self.c/'c0.log').write_text('tampered')
        with self.assertRaisesRegex(ValueError,'log hash mismatch'): audit(self.a,self.c)

    def test_distinguish_published_and_current_candidate_target(self):
        self.recommendation.update(route='update_published_card',target_kind='current_candidate',target_id='S0');self.write_author()
        with self.assertRaisesRegex(ValueError,'invalid recommendation route'): audit(self.a)

    def test_reinforcement_delta_missing_evidence_field_blocks(self):
        before=copy.deepcopy(self.b['draft_cards'][0]);before['fact_sources']=[];before['urls']=['https://example.org/old'];self.b['draft_cards'][0]['urls']=['https://example.org/new']
        self.recommendation.update(route='reinforce_current_candidate',target_kind='current_candidate',target_id='S1',target_snapshot_sha256=self.write(self.a,'comparison_card.json',before))
        self.w['field_changes']=[{'field':'urls','before':before['urls'],'after':self.b['draft_cards'][0]['urls'],'source_ids':['E1']}];self.write_author()
        with self.assertRaisesRegex(ValueError,'material delta incomplete'): audit(self.a)
        self.w['field_changes'].append({'field':'fact_sources','before':[],'after':self.sources,'source_ids':['E1']});self.write_author();self.assertEqual(audit(self.a)['status'],'PASS_HANDOFF_BINDING_ONLY')


if __name__ == '__main__':
    unittest.main()
