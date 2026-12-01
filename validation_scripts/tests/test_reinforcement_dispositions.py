"""Regression tests for 0.7C reinforcement accounting (not update approval)."""
import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from validation_scripts.card_run_v4_binding_hardening import (
    Blocked, validate_reinforcement_dispositions,
)

class ReinforcementDispositionsTest(unittest.TestCase):
    def setUp(self):
        self.source = {
            "existing_reinforcement": [
                {"story_id": "article-a", "baseline_match": ["OLD1","OLD2"]},
                {"story_id": "article-b", "grouped_story_ids": ["article-c"], "baseline_match": []},
            ],
            "strict_passed_spec": [{"spec_id":"NEW-SPEC"}],
        }
        self.baseline = [{"id":"OLD1"},{"id":"OLD2"}]
        self.operations = {"insert":[{"card":{"id":"NEW1","source_spec_id":"NEW-SPEC"}}],
                           "update":[{"id":"OLD1"}], "related_add":[]}
        def decision(kind,target,action):
            d = {"target_kind":kind, "target_id":target, "disposition":action,
                 "reason":"fixture review reason","checked_artifact_refs":["actual.json"]}
            if action=="deferred": d["reopen_if"]="obtain source"
            return d
        self.rows = [
            {"candidate_identity":"article-a","target_decisions":[
                decision("published_card","OLD1","published_update"),
                decision("published_card","OLD2","comparison_only")]},
            {"candidate_identity":"article-b","target_decisions":[
                decision("current_run_spec","NEW-SPEC","current_run_reinforcement")]},
            {"candidate_identity":"article-c","target_decisions":[
                decision("unresolved_target",None,"deferred")]},
        ]

    def validate(self, rows=None, operations=None):
        return validate_reinforcement_dispositions(
            self.source, self.rows if rows is None else rows,
            self.operations if operations is None else operations,
            self.baseline, check_ref=lambda ref: self.assertEqual(ref,"actual.json"))

    def test_exact_accounting_only(self):
        self.assertEqual(self.validate(), {"reinforcement_candidates":3,
                         "reviewed_candidates":3,"published_update_targets":1})

    def test_empty_or_missing_grouped_identity_blocked(self):
        for rows in ([],self.rows[:-1]):
            with self.subTest(rows=len(rows)), self.assertRaisesRegex(Blocked,"reinforcement accounting missing"):
                self.validate(rows)

    def test_duplicate_identity_blocked(self):
        with self.assertRaisesRegex(Blocked,"unknown or duplicated"):
            self.validate(self.rows+[self.rows[0]])

    def test_missing_comparison_peer_blocked(self):
        rows=copy.deepcopy(self.rows); rows[0]["target_decisions"].pop()
        with self.assertRaisesRegex(Blocked,"comparison targets not accounted"):
            self.validate(rows)

    def test_unknown_published_target_blocked(self):
        rows=copy.deepcopy(self.rows); rows[0]["target_decisions"][0]["target_id"]="MISSING"
        with self.assertRaisesRegex(Blocked,"not in locked canonical"):
            self.validate(rows)

    def test_missing_update_operation_blocked(self):
        ops=copy.deepcopy(self.operations); ops["update"]=[]
        with self.assertRaisesRegex(Blocked,"missing exact operation target"):
            self.validate(operations=ops)

    def test_undeclared_update_target_blocked(self):
        ops=copy.deepcopy(self.operations); ops["update"].append({"id":"OLD2"})
        with self.assertRaisesRegex(Blocked,"update target accounting mismatch"):
            self.validate(operations=ops)

    def test_current_run_not_published_update(self):
        rows=copy.deepcopy(self.rows); rows[1]["target_decisions"][0]["disposition"]="published_update"
        with self.assertRaisesRegex(Blocked,"invalid current-run"):
            self.validate(rows)

    def test_current_run_requires_inserted_representative(self):
        ops=copy.deepcopy(self.operations); ops["insert"]=[]
        with self.assertRaisesRegex(Blocked,"lacks inserted representative"):
            self.validate(operations=ops)

    def test_unresolved_not_passing_and_reopen_required(self):
        for key,value in (("disposition","published_update"),("reopen_if","")):
            rows=copy.deepcopy(self.rows); rows[2]["target_decisions"][0][key]=value
            with self.assertRaises(Blocked): self.validate(rows)

    def test_source_refs_and_reason_required(self):
        for key,value in (("checked_artifact_refs",[]),("reason","")):
            rows=copy.deepcopy(self.rows); rows[0]["target_decisions"][0][key]=value
            with self.assertRaises(Blocked): self.validate(rows)

if __name__=="__main__":
    unittest.main()
