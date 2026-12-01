"""Native update-route regressions. Sources/review receipts are synthetic fixtures."""
import contextlib
import copy
import hashlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from validation_scripts import editorial_handoff_check as handoff
from validation_scripts import published_update_contract as updates
from validation_scripts import stage_b_evidence_gate as evidence
from validation_scripts import stage_lineage_contract_check as lineage

ROOT = Path(__file__).resolve().parents[2]


def update_fixture(original_spec=None):
    sources = [
        {"source_id": key, "source_url": url, "source_quote": "확인",
         "source_quote_status": "body_quote_verified", "body_text": "확인",
         "fetched_at": "2026-12-01T00:00:00Z"}
        for key, url in [("E1", "https://example.org/official"), ("E2", "https://example.net/report")]
    ]
    before = dict({key: "확인" for key in handoff.FIELDS}, id="2026-11-30_KR_01",
                  date="2026-11-30", related=[], urls=[sources[0]["source_url"]],
                  fact_sources=sources[:1], event_fingerprint="same-event",
                  related_lineage={"status": "PASS", "relation_type": "new_unrelated_event", "related_ids": []},
                  date_role={"selected_date": "2026-11-30", "basis": "official event date"})
    before["title"] = "기존"
    if original_spec is not None:
        before["source_spec_id"] = original_spec
    after = copy.deepcopy(before)
    after.update(title="확인", fact_sources=copy.deepcopy(sources), urls=[x["source_url"] for x in sources],
                 source_diversity_status="PASS_MULTI_SOURCE", single_source_exception=None)
    spec = {
        "operation_type": "update_published_card", "update_spec_id": "U1",
        "target_card_id": before["id"], "target_source_spec_id": original_spec,
        "contributor_story_ids": ["article-a", "article-b"],
        "baseline_card_sha256": updates.canonical_card_sha256(before),
        "update_actions": ["add_source", "correct_fact"],
        "reason": "Official correction changes the displayed title and corroborating source.",
        "evidence_needed_for_stage_b": ["Read the corrected announcement and independent report."],
    }
    identity = {key: copy.deepcopy(spec[key]) for key in updates.IDENTITY_FIELDS}
    row = dict(copy.deepcopy(after), **identity, card_after=copy.deepcopy(after),
               related_evidence_review={"status": "PASS", "reason": "same published event"})
    package = dict(identity, sources=copy.deepcopy(sources),
                   source_discovery_status="completed_verified_source_found",
                   source_discovery_ledger=[{"query": "correction", "outcome": "source found"}])
    b = {
        "stage": "B", "run_id": "fixture-run", "base_main_commit_sha": "a" * 40,
        "base_full_blob_sha": "b" * 40, "strict_passed_spec": [], "strict_passed_spec_count": 0,
        "stage_b_accounting_matches_strict_passed_spec_count": True,
        "update_specs": [copy.deepcopy(spec)], "update_spec_count": 1,
        "stage_b_accounting_matches_update_spec_count": True,
        "lineage_integrity_status": "PASS", "stage_a_validity_guard_applied": True,
        "update_spec_binding_preserved": True, "superseded_lineage_mixed": False,
        "manual_integrated_rule_mixed": False, "previous_run_output_mixed": False,
        "draft_cards": [row], "evidence_packages": [package],
        "stage_a_support_sources_attempted": [{"source_id": "E2", "attempted": True}],
        "source_independence_ledger": [{"source_ids": ["E1", "E2"], "independent": True}],
        "source_unique_url_count": 2, "source_unique_domain_count": 2, "source_independent_owner_count": 2,
        "source_role_coverage": ["primary", "independent"], "source_synthesis_plan": "Compare exact corrected wording.",
    }
    return before, after, spec, b


def c_row_from_b(row):
    c = copy.deepcopy(row)
    c.update(stage_b_lineage={"update_spec_id": c["update_spec_id"]},
             source_story_ids=copy.deepcopy(c["contributor_story_ids"]),
             update_acceptance_guard_applied=True, accepted_pool_lineage_status="PASS",
             state="accepted_fact_safe", stage_c_only=True,
             source_diversity_status="PASS_MULTI_SOURCE", source_diversity_measure={},
             source_diversity_roles=["primary", "independent"], source_synthesis_applied=True,
             source_synthesis_fields=["title"], source_synthesis_audit={},
             single_source_exception=None, source_published_date="2026-11-30", visible_quote_date="2026-11-30")
    return c


def write_json(folder, name, obj):
    path = folder / name
    path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    return handoff.sha(path)


def make_update_handoff(folder, original_spec=None):
    """Write a complete synthetic custody package for reuse in integration tests."""
    author, review = folder / "author", folder / "review"
    author.mkdir(parents=True); review.mkdir(parents=True)
    before, after, spec, b = update_fixture(original_spec)
    identity = {key: copy.deepcopy(spec[key]) for key in updates.IDENTITY_FIELDS}
    recommendation = {
        "route": "update_published_card", "target_kind": "published_card", "target_id": before["id"],
        "new_fact": "The official correction changes the existing title.", "reason": "same event corrected",
        "baseline_comparison_ref": "comparison_card.json",
        "target_snapshot_sha256": write_json(author, "comparison_card.json", before),
    }
    r = dict(identity, researcher_id="researcher", sources=copy.deepcopy(after["fact_sources"]),
             claim_catalogue=[{"claim_id": "Q1", "fact": "확인", "scope": "corrected event",
                               "source_ids": ["E1", "E2"]}], editorial_recommendation=recommendation)
    claims = [{"claim_id": key, "field": key, "start": 0, "end": len(after[key]),
               "text": after[key], "text_sha256": hashlib.sha256(after[key].encode()).hexdigest(),
               "source_ids": ["E1", "E2"], "research_claim_ids": ["Q1"],
               "evidence_locators": [{"source_id": s["source_id"], "source_url": s["source_url"],
                                     "locator": "paragraph 1"} for s in r["sources"]]} for key in handoff.FIELDS]
    delta = [{"field": key, "before": before.get(key), "after": after.get(key),
              "before_present": key in before, "after_present": key in after, "source_ids": ["E1", "E2"]}
             for key in sorted(before.keys() | after.keys()) if before.get(key) != after.get(key) or (key in before) != (key in after)]
    w = dict(identity, writer_id="writer", author_execution_id="author",
             draft={key: after[key] for key in handoff.FIELDS}, card_after=copy.deepcopy(after),
             claims=claims, field_changes=delta, editorial_recommendation=recommendation)
    sh = write_json(author, "selection_spec.json", spec)
    rh = write_json(author, "research.json", r)
    w["research_sha256"] = rh
    wh = write_json(author, "writing.json", w)
    bh = write_json(author, "stage_b.partition.json", b)
    write_json(author, "checks.json", {
        "selection_sha256": sh, "research_sha256": rh, "writing_sha256": wh, "stage_b_sha256": bh,
        "validators": [{"validator": key, "subject_sha256": bh, "exit_code": 0} for key in sorted(handoff.B_CHECKS)],
    })
    binding = {"stage_b_file_sha256": bh, "writing_file_sha256": wh, "research_file_sha256": rh}
    pre = write_json(review, "source_first.json", {"assessment": "synthetic source-first fixture"})
    decision = {"update_spec_id": "U1", "reviewer": "reviewer", "outcome": "accepted_fact_safe",
                "source_first_precheck": {"path": "source_first.json", "sha256": pre}}
    dh = write_json(review, "decision.json", decision)
    c = {key: b[key] for key in ("run_id", "base_main_commit_sha", "base_full_blob_sha")}
    c.update(stage="C", reviewer="reviewer", reviewer_separate_from_B_authors=True,
             update_acceptance_guard_applied=True, accepted_pool_lineage_status="PASS",
             input_artifact_refs=binding, accepted_fact_safe=[c_row_from_b(b["draft_cards"][0])],
             independent_decision_binding={"decision": {"sha256": dh}})
    ch = write_json(review, "stage_c.partition.json", c)
    def receipts(keys, subject, prefix):
        records = []
        for index, key in enumerate(sorted(keys)):
            name = f"{prefix}{index}.log"
            path = review / name
            path.write_text("synthetic fixture receipt", encoding="utf-8")
            records.append({"validator": key, "subject_sha256": subject, "exit_code": 0,
                            "log": {"path": name, "sha256": handoff.sha(path)}})
        return records
    write_json(review, "native_receipt.json", {
        "update_spec_id": "U1", "reviewer": "reviewer", "outcome": "accepted_fact_safe",
        "input_binding": binding, "C": {"sha256": ch},
        "B_checks": receipts(handoff.B_CHECKS, bh, "b"),
        "C_checks": receipts(handoff.B_CHECKS - {"stage_b_evidence_gate.py"}, ch, "c"),
    })
    return author, review, before, after, spec, b, c


class PublishedUpdateStageTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)

    def cli(self, script, args, value):
        p = self.folder / "input.json"
        p.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
        return subprocess.run([sys.executable, str(ROOT / "validation_scripts" / script), *args, str(p)], text=True, capture_output=True, cwd=ROOT.parent)

    def test_update_evidence_gate_native_cli_without_fake_strict(self):
        b = update_fixture()[3]
        result = self.cli("stage_b_evidence_gate.py", [], b)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(b["strict_passed_spec"], [])

    def test_update_does_not_skip_source_evidence(self):
        b = update_fixture()[3]
        b["evidence_packages"][0]["sources"] = []
        self.assertTrue(any("no source list" in message for message in evidence.audit(b)))

    def test_update_target_or_contributor_drift_blocks(self):
        for key, value in [("target_card_id", "other"), ("contributor_story_ids", ["different"]), ("baseline_card_sha256", "f" * 64)]:
            b = update_fixture()[3]
            b["draft_cards"][0][key] = value
            with self.subTest(key=key):
                self.assertTrue(any("binding differs" in message for message in evidence.audit(b)))

    def test_update_counts_are_separate_from_new_card_counts(self):
        b = update_fixture()[3]
        b["strict_passed_spec_count"] = 1
        self.assertTrue(evidence.audit(b))
        b["strict_passed_spec_count"] = 0
        b["update_spec_count"] = 0
        self.assertTrue(any("update_spec_count" in message for message in evidence.audit(b)))

    def test_contributor_order_is_not_an_identity_change(self):
        b = update_fixture()[3]
        b["draft_cards"][0]["contributor_story_ids"].reverse()
        self.assertEqual(evidence.audit(b), [])

    def test_json_delta_does_not_confuse_boolean_and_numeric_values(self):
        self.assertFalse(handoff.same_json({"count": True}, {"count": 1}))
        self.assertTrue(handoff.same_json({"count": 1.0}, {"count": 1}))

    def test_hidden_B_alias_is_rejected_by_all_three_native_gates(self):
        b = update_fixture()[3]
        b['draft_card'] = copy.deepcopy(b['draft_cards'][0])
        b['draft_card']['update_spec_id'] = 'UNDISPOSED_UPDATE'
        self.assertTrue(any('populated alias draft_card' in error for error in evidence.audit(b)))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(lineage.check_stage_b(b), 1)
        result = self.cli('stage_artifact_contract_check.py', ['B'], b)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('populated alias draft_card', result.stdout)

    def test_claimed_nonzero_update_count_with_empty_buckets_blocks(self):
        b = update_fixture()[3]
        b.update(update_specs=[], draft_cards=[])
        self.assertTrue(any('including zero' in error for error in evidence.audit(b)))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(lineage.check_stage_b(b), 1)
        self.assertNotEqual(self.cli('stage_artifact_contract_check.py', ['B'], b).returncode, 0)
        b['update_spec_count'] = 0
        self.assertEqual(evidence.audit(b), [])

    def test_hidden_C_alias_cannot_pass_handoff_or_native_gates(self):
        author, review, _, _, _, _, c = make_update_handoff(self.folder)
        c['accepted_fact_safe_with_warnings'] = [copy.deepcopy(c['accepted_fact_safe'][0])]
        c['accepted_fact_safe_with_warnings'][0]['update_spec_id'] = 'UNREVIEWED_EXTRA'
        ch = write_json(review, 'stage_c.partition.json', c)
        receipt = json.loads((review / 'native_receipt.json').read_text())
        receipt['C']['sha256'] = ch
        for item in receipt['C_checks']:
            item['subject_sha256'] = ch
        write_json(review, 'native_receipt.json', receipt)
        with self.assertRaisesRegex(ValueError, 'populated alias accepted_fact_safe_with_warnings'):
            handoff.audit(author, review)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(lineage.check_stage_c(c), 1)
        result = self.cli('stage_artifact_contract_check.py', ['C'], c)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('populated alias accepted_fact_safe_with_warnings', result.stdout)

    def test_undeclared_output_and_duplicate_evidence_block(self):
        b = update_fixture()[3]
        b["draft_cards"][0]["update_spec_id"] = "undeclared"
        self.assertTrue(any("accounted for exactly" in message for message in evidence.audit(b)))
        b = update_fixture()[3]
        b["evidence_packages"].append(copy.deepcopy(b["evidence_packages"][0]))
        self.assertIn("duplicate evidence package identity", evidence.audit(b))

    def test_new_card_still_requires_strict_count_and_no_downstream_flags(self):
        b = update_fixture()[3]
        new = {"source_spec_id": "S1", "evidence_package": b["evidence_packages"][0]}
        b["strict_passed_spec"] = [{"spec_id": "S1"}]
        b["strict_passed_spec_count"] = 1
        b["draft_cards"].append(new)
        self.assertEqual(evidence.audit(b), [])
        new["publish_ready"] = True
        self.assertTrue(any("downstream" in message for message in evidence.audit(b)))

    def test_B_C_native_lineage_without_new_card_guards(self):
        _, _, _, b = update_fixture()
        c = {"update_acceptance_guard_applied": True, "accepted_fact_safe": [c_row_from_b(b["draft_cards"][0])]}
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(lineage.check_stage_b(b), 0)
            self.assertEqual(lineage.check_stage_c(c), 0)
        c["accepted_fact_safe"][0]["content_enriched"] = True
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(lineage.check_stage_c(c), 1)

    def test_native_stage_artifact_B_C_and_04(self):
        _, _, _, b = update_fixture()
        c = {"stage": "C", "update_acceptance_guard_applied": True, "accepted_pool_lineage_status": "PASS",
             "accepted_fact_safe": [c_row_from_b(b["draft_cards"][0])]}
        row = copy.deepcopy(b["draft_cards"][0]); row["addability_outcome"] = "update_merge_safe"
        p4 = {"stage": "0.4", "lineage_guard": "PASS", "addable_merge_safe": [row]}
        for stage, payload in [("B", b), ("C", c), ("0.4", p4)]:
            with self.subTest(stage=stage):
                result = self.cli("stage_artifact_contract_check.py", [stage], payload)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        row["addability_outcome"] = "addable_merge_safe_new_unrelated"
        self.assertNotEqual(self.cli("stage_artifact_contract_check.py", ["0.4"], p4).returncode, 0)

    def test_card_after_missing_or_mirrored_evidence_drift_blocks(self):
        b = update_fixture()[3]
        del b["draft_cards"][0]["card_after"]
        self.assertNotEqual(self.cli("stage_artifact_contract_check.py", ["B"], b).returncode, 0)
        b = update_fixture()[3]
        b["draft_cards"][0]["card_after"]["title"] = "drift"
        self.assertNotEqual(self.cli("stage_artifact_contract_check.py", ["B"], b).returncode, 0)

    def test_exact_update_handoff_with_and_without_original_source_spec(self):
        for index, original in enumerate([None, "OLD-SPEC"]):
            author, review, *_ = make_update_handoff(self.folder / str(index), original)
            result = handoff.audit(author, review)
            self.assertEqual(result["recorded_C_outcome"], "accepted_fact_safe")
            self.assertFalse(result["publication_authorized"])

    def test_full_delta_includes_nonvisible_metadata(self):
        author, _, *_ = make_update_handoff(self.folder)
        w = json.loads((author / "writing.json").read_text())
        w["field_changes"] = [x for x in w["field_changes"] if x["field"] != "urls"]
        write_json(author, "writing.json", w)
        # Rebind B checks to the new author revision: the missing delta itself must fail.
        checks = json.loads((author / "checks.json").read_text())
        checks["writing_sha256"] = handoff.sha(author / "writing.json")
        write_json(author, "checks.json", checks)
        with self.assertRaisesRegex(ValueError, "material delta incomplete"):
            handoff.audit(author)

    def test_stale_independent_C_and_target_snapshot_block(self):
        author, review, *_ = make_update_handoff(self.folder)
        (author / "comparison_card.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "target snapshot"):
            handoff.audit(author, review)

    def test_changed_B_evidence_stales_independent_C(self):
        author, review, *_ = make_update_handoff(self.folder)
        b = json.loads((author / "stage_b.partition.json").read_text())
        b["evidence_packages"][0]["source_discovery_ledger"].append({"query": "new query", "outcome": "rechecked"})
        bh = write_json(author, "stage_b.partition.json", b)
        checks = json.loads((author / "checks.json").read_text()); checks["stage_b_sha256"] = bh
        for receipt in checks["validators"]:
            receipt["subject_sha256"] = bh
        write_json(author, "checks.json", checks)
        with self.assertRaisesRegex(ValueError, "C input hash mismatch"):
            handoff.audit(author, review)

    def test_update_fragment_cannot_skip_full_A_authority(self):
        spec = update_fixture()[2]
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(lineage.check_stage_a({"update_specs": [spec]}), 1)

    def test_A_update_recommendation_keeps_strict_count_zero(self):
        spec = update_fixture()[2]
        data = {"stage": "A", "update_specs": [spec], "strict_passed_spec": [],
                "summary": {"strict_passed_spec_count": 0, "update_spec_count": 1, "ledger_matches_story_count": True},
                "source_prompt_version": "STAGE_A_INTEGRATED_SELECTOR_V4_20260901",
                "source_prompt_sha256": handoff.sha(ROOT / "docs/llm_prompts/v1/01_PROMPT_0_1_Stage_A.md"),
                "next_call_recommendation": {"recommended_next_call": "Stage B update research", "recommended_prompt_id": "Prompt 0.2",
                                             "recommended_input_universe": "Stage A update_specs[] only", "reason": "Read correction evidence.",
                                             "blocked_items_summary": []}}
        for field in ("stage_a_validity_status", "artifact_consistency_status", "csv_schema_status", "review_pool_partition_status",
                      "review_pool_carry_forward_ledger_status", "strict_pass_gate_metadata_status", "baseline_duplicate_screen_status"):
            data[field] = "PASS"
        original = copy.deepcopy(data)
        self.assertEqual(lineage._validate_update_research_recommendation(data), [])
        projected = lineage._project_full_stage_a_for_v3_compat(data)
        self.assertEqual(data, original)
        self.assertEqual(projected["strict_passed_spec"], [])
        self.assertEqual(projected["summary"]["strict_passed_spec_count"], 0)
        self.assertEqual(projected["update_specs"], [spec])
        data["source_prompt_sha256"] = "0" * 64
        self.assertTrue(any("source_prompt_sha256" in message for message in lineage._validate_update_research_recommendation(data)))
        data["source_prompt_sha256"] = original["source_prompt_sha256"]
        data["next_call_recommendation"]["recommended_input_universe"] = "all candidates"
        self.assertTrue(lineage._validate_update_research_recommendation(data))


if __name__ == "__main__":
    unittest.main()
