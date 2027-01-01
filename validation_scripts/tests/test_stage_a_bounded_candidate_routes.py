"""Portable regression; no run-specific or private data. Candidate retention is not promotion."""
import copy
import unittest
from validation_scripts import stage_a_full_v3_completeness_review4943878732 as routecheck
from validation_scripts.stage_a_v4_contract import validate_stage_a_v4_payload

NO_ANCHOR = "pending_bounded_review_no_anchor"
UNRESOLVED = "pending_bounded_review_anchor_unresolved"

def candidate(anchored=False):
    return {
        "story_id": "SYNTHETIC-TEST-ID",
        "ledger_decision": "candidate_review_pool",
        "review_pool_partition": "candidate_review_pool",
        "review_pool_subtype": "general_candidate",
        "candidate_route_readiness": UNRESOLVED if anchored else NO_ANCHOR,
        "structural_value_override_applied": None,
        "formal_approval": False,
        "anchor_classes": ["policy_regulatory_anchor"] if anchored else [],
        "reason": "Source lacks an established execution event.",
        "promotion_precondition": "Obtain exact adoption instrument and scope.",
        "bounded_review_question": "Which legal stage applies?",
        "recommended_next_action": "Check the source and retain until resolved.",
        "why_not_strict_passed_spec": "Execution and cardability remain unresolved.",
        "execution_credibility_gate": {"status": "REVIEW", "reason": "No proven route", "anchor_strength": "weak" if anchored else "unknown"},
        "independent_cardability_gate": {"status": "REVIEW", "reason": "Evidence incomplete"},
        "related_prepass": {"status": "HOLD"},
    }

def errors(item):
    result = []
    routecheck._validate_candidate_review_routes({"candidate_review_pool": [item]}, result)
    return result

class BoundedCandidateRoutes(unittest.TestCase):
    def test_bounded_candidate_retained(self):
        for anchored in (False, True):
            with self.subTest(anchored=anchored):
                self.assertEqual(errors(candidate(anchored)), [])

    def test_no_implicit_exception(self):
        for marker in (None, "", "unknown", 1, [], {}):
            with self.subTest(marker=marker):
                self.assertTrue(errors(dict(candidate(), candidate_route_readiness=marker)))

    def test_explicit_boolean_false_only(self):
        for value in (None, True, 0, 1, "false", "true", [], {}):
            with self.subTest(value=value):
                self.assertTrue(errors(dict(candidate(), formal_approval=value)))
        item=candidate()
        del item["formal_approval"]
        self.assertTrue(errors(item))

    def test_invalid_subtype_returns_finding_not_exception(self):
        for value in (None, [], {}, "fake"):
            with self.subTest(value=value):
                self.assertTrue(errors(dict(candidate(), review_pool_subtype=value)))

    def test_no_route_or_strict_claim(self):
        mutations = {
            "selection_route": "execution_anchor_route",
            "execution_anchor_type": "announcement",
            "execution_anchor_strength": "strong",
            "structural_value_override_applied": False,
            "structural_value_override_reason": "asserted",
            "structural_selector_policy_version": "V3",
            "strict_gate_check": "PASS",
            "strict_pass_gate": {"status":"PASS"},
            "strict_spec_id": "SPEC-X",
            "spec_id": "SPEC-X",
            "ledger_decision": "strict_passed_spec",
            "review_pool_partition": "strict_passed_spec",
        }
        for key,value in mutations.items():
            with self.subTest(key=key):
                self.assertTrue(errors(dict(candidate(), **{key:value})))

    def test_required_question_and_reasons(self):
        for key in ("reason","promotion_precondition","bounded_review_question","recommended_next_action","why_not_strict_passed_spec"):
            with self.subTest(key=key):
                item=candidate();del item[key]
                self.assertTrue(errors(item))
                self.assertTrue(errors(dict(candidate(), **{key:"  "})))

    def test_anchors_and_gates(self):
        for anchors in ([], ["invalid"], ["policy_regulatory_anchor","policy_regulatory_anchor"], ["policy_regulatory_anchor",{}]):
            with self.subTest(anchors=anchors):
                self.assertTrue(errors(dict(candidate(True),anchor_classes=anchors)))
        self.assertTrue(errors(dict(candidate(),anchor_classes=["policy_regulatory_anchor"])))
        item=candidate();item["execution_credibility_gate"]["status"]="PASS"
        self.assertTrue(errors(item))
        item=candidate(True);item["execution_credibility_gate"]["anchor_strength"]="strong"
        self.assertTrue(errors(item))
        item=candidate(True)
        for key in ("execution_credibility_gate","independent_cardability_gate","related_prepass"):
            item[key]["status"]="PASS"
        self.assertTrue(errors(item))

    def test_delegation_to_original_route_checker(self):
        item=candidate()
        item.pop("candidate_route_readiness")
        expected=routecheck.route_package_errors(item)
        self.assertTrue(expected)
        self.assertEqual(len(errors(item)),len(expected))
        self.assertTrue(all(any(e in m for m in errors(item)) for e in expected))

    def test_strict_marker_rejected_even_when_other_fields_independently_pass(self):
        for marker in (NO_ANCHOR,UNRESOLVED,"invalid"):
            strict={"spec_id":"SYNTHETIC-STRICT","candidate_route_readiness":marker}
            findings=validate_stage_a_v4_payload({"strict_passed_spec":[strict]})
            self.assertTrue(any("candidate_route_readiness is restricted" in m for m in findings))
        no_marker=validate_stage_a_v4_payload({"strict_passed_spec":[{"spec_id":"SYNTHETIC-STRICT"}]})
        self.assertFalse(any("candidate_route_readiness is restricted" in m for m in no_marker))

if __name__ == "__main__":
    unittest.main()
