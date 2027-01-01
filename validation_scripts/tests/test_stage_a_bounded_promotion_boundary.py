"""Active full-artifact 0.1P boundary regression; synthetic fixture only.

The tests exercise the existing Stage A gate, not authorization of a real
promotion. No R2 run material, baseline card, or reviewer identity is used.
"""
import copy
import io
import unittest
from contextlib import redirect_stdout
from validation_scripts import stage_lineage_contract_check as lineage
from validation_scripts import stage_a_full_v3_completeness_review4943878732 as routes
from validation_scripts import stage_artifact_contract_check as artifact_check
from validation_scripts import stage_a_v4_contract as v4
from validation_scripts import stage_a_v4_hardening as hardening
from validation_scripts.tests import test_stage_a_v4_required_docs_authority as fixture

PENDING = ("pending_bounded_review_no_anchor", "pending_bounded_review_anchor_unresolved")


def valid_full_artifact():
    return fixture.StageAV4RequiredDocsAuthorityTest().active_full_artifact()


def run_gate(payload, full):
    output = io.StringIO()
    with redirect_stdout(output):
        result = lineage.check_stage_a_full(payload) if full else lineage.check_stage_a(payload)
    return result, output.getvalue()


class BoundedPromotionBoundary(unittest.TestCase):
    def test_valid_realistic_strict_fixture_passes_both_active_entrypoints(self):
        artifact = valid_full_artifact()
        self.assertEqual(v4.validate_stage_a_v4_payload(artifact), [])
        self.assertEqual(hardening.validate_stage_a_v4_hardening_payload(artifact), [])
        self.assertEqual(routes.route_package_errors(artifact["strict_passed_spec"][0]), [])
        before = copy.deepcopy(artifact)
        for full in (False, True):
            with self.subTest(full=full):
                result, output = run_gate(artifact, full)
                self.assertEqual(result, 0, output)
                self.assertIn("PASS_STAGE_A_SCHEMA_CONTRACT", output)
                self.assertEqual(artifact, before)

    def test_pending_marker_cannot_ride_otherwise_valid_strict_spec(self):
        for marker in (*PENDING, "unknown"):
            for full in (False, True):
                with self.subTest(marker=marker, full=full):
                    artifact = valid_full_artifact()
                    self.assertEqual(run_gate(artifact, full)[0], 0)
                    artifact["strict_passed_spec"][0]["candidate_route_readiness"] = marker
                    result, output = run_gate(artifact, full)
                    self.assertEqual(result, 1, output)
                    self.assertIn("candidate_route_readiness is restricted", output)

    def test_promotion_alias_only_is_not_a_stage_a_exit(self):
        for full in (False, True):
            with self.subTest(full=full):
                artifact = valid_full_artifact()
                artifact["promoted_strict_passed_spec"] = artifact.pop("strict_passed_spec")
                self.assertEqual(artifact_check.collect_items(artifact, "A"), [])
                result, output = run_gate(artifact, full)
                self.assertEqual(result, 1, output)
                self.assertIn("strict_passed_spec", output)

    def test_empty_canonical_strict_and_positive_alias_do_not_authorize_stage_b(self):
        artifact = valid_full_artifact()
        artifact["promoted_strict_passed_spec"] = artifact["strict_passed_spec"]
        artifact["strict_passed_spec"] = []
        self.assertEqual(artifact_check.collect_items(artifact, "A"), [])
        findings = []
        routes._validate_next_call_safety(artifact, findings)
        self.assertTrue(any("only when every Stage A safety gate passes" in x for x in findings), findings)
        for full in (False, True):
            self.assertEqual(run_gate(artifact, full)[0], 1)

    def test_noncanonical_promotion_alias_does_not_extend_strict_queue(self):
        artifact = valid_full_artifact()
        strict = copy.deepcopy(artifact["strict_passed_spec"])
        invented = copy.deepcopy(strict[0])
        invented["spec_id"] = "SYNTHETIC-ALIASED-UNAUTHORIZED"
        artifact["promoted_strict_passed_spec"] = [invented]
        self.assertEqual(artifact_check.collect_items(artifact, "A"), strict)
        self.assertNotIn(invented, artifact_check.collect_items(artifact, "A"))

    def test_each_safety_gate_independently_prevents_stage_b_recommendation(self):
        for gate in routes._NEXT_CALL_PASS_FIELDS:
            for full in (False, True):
                with self.subTest(gate=gate, full=full):
                    artifact = valid_full_artifact()
                    artifact[gate] = "HOLD"
                    result, output = run_gate(artifact, full)
                    self.assertEqual(result, 1, output)
                    self.assertIn(gate, output)

    def test_retention_alone_is_not_a_promotion(self):
        artifact = valid_full_artifact()
        retained = {"story_id": "SYNTHETIC-REVIEW-ONLY", "candidate_route_readiness": PENDING[0]}
        artifact["candidate_review_pool"] = [retained]
        self.assertEqual(artifact_check.collect_items(artifact, "A"), artifact["strict_passed_spec"])
        self.assertNotIn(retained, artifact_check.collect_items(artifact, "A"))


if __name__ == "__main__":
    unittest.main()
