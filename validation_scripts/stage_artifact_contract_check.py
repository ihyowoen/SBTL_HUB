#!/usr/bin/env python3
"""Stage-exit schema contract checker for lineage, dates, source audit and Related."""
from __future__ import annotations

import argparse
from collections import Counter
import json
import re
import subprocess
import sys
from pathlib import Path

# Direct execution (`python validation_scripts/stage_artifact_contract_check.py`)
# starts with validation_scripts/ rather than the repository root on sys.path.
# Add the root before absolute package imports so the documented 0.7/0.8 CLI
# works exactly like module/unittest execution.
_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from validation_scripts.stage_a_v4_contract import validate_stage_a_v4_spec
from validation_scripts.stage_a_v4_hardening import validate_stage_a_v4_hardening
from validation_scripts import card_run_v4_binding_hardening as _content_binding
from validation_scripts import content_enrichment_core as _content_core
from validation_scripts import published_update_contract as _updates
from validation_scripts.stage_b_evidence_gate import native_accounting_findings, native_update_declared
from validation_scripts.editorial_handoff_check import native_c_alias_findings

STAGE_TOP_LEVEL = {
    "A": [
        "stage_a_validity_status", "artifact_consistency_status", "csv_schema_status",
        "review_pool_partition_status", "strict_pass_gate_metadata_status",
        "baseline_duplicate_screen_status",
    ],
    "B": [
        "lineage_integrity_status", "stage_a_validity_guard_applied",
        "strict_gate_metadata_preserved", "execution_anchor_metadata_preserved",
        "superseded_lineage_mixed", "manual_integrated_rule_mixed",
        "previous_run_output_mixed",
    ],
    "C": [
        "strict_gate_acceptance_guard_applied", "accepted_pool_lineage_status",
    ],
    "0.4": ["lineage_guard"],
    "0.5": ["lineage_integrity_status"],
    "0.6": ["upstream_lineage_integrity", "lineage_and_anchor_guard"],
    "0.7": ["lineage_and_anchor_guard"],
    "0.8": ["github_main_sync_gate", "lineage_merge_gate"],
}

# Presence is not enough for a production stage exit. These are the positive
# values required when an artifact is used to authorize a downstream formal
# operation. A batch carrying a blocked/false guard cannot be counted merely
# because its top-level `status` marker says PASS.
STAGE_TOP_LEVEL_EXPECTED = {
    "A": {
        "stage_a_validity_status": "PASS",
        "artifact_consistency_status": "PASS",
        "csv_schema_status": "PASS",
        "review_pool_partition_status": "PASS",
        "strict_pass_gate_metadata_status": "PASS",
        "baseline_duplicate_screen_status": "PASS",
    },
    "B": {
        "lineage_integrity_status": "PASS",
        "stage_a_validity_guard_applied": True,
        "strict_gate_metadata_preserved": True,
        "execution_anchor_metadata_preserved": True,
        "superseded_lineage_mixed": False,
        "manual_integrated_rule_mixed": False,
        "previous_run_output_mixed": False,
    },
    "C": {
        "strict_gate_acceptance_guard_applied": True,
        "accepted_pool_lineage_status": "PASS",
    },
    "0.4": {"lineage_guard": "PASS"},
    "0.5": {"lineage_integrity_status": "PASS"},
    "0.6": {
        "upstream_lineage_integrity": "PASS",
        "lineage_and_anchor_guard": "PASS",
    },
    "0.7": {"lineage_and_anchor_guard": "PASS"},
}

# A declared stage is authoritative. In particular, repair/revise artifacts such
# as 0.2R/0.3R may not masquerade as the re-established ordinary B/C exits just
# because they happen to carry a similarly named bucket.
DECLARED_STAGE_ALIASES = {
    "A": {"a", "stage_a", "0.1"},
    "B": {"b", "stage_b", "0.2"},
    "C": {"c", "stage_c", "0.3"},
    "0.4": {"0.4"},
    "0.5": {"0.5"},
    "0.6": {"0.6"},
    "0.7": {"0.7"},
    "0.8": {"0.8"},
}

BUCKETS = {
    "A": ["strict_passed_spec", "update_specs"],
    "B": ["draft_cards", "draft_card"],
    "C": ["accepted_fact_safe", "revise_required", "rejected"],
    "0.4": ["addable_merge_safe"],
    "0.5": ["evidence_complete_and_source_claim_covered"],
    "0.6": ["content_enriched_and_language_polished"],
    "0.7": ["publish_ready"],
    "0.8": ["github_merge_ready"],
}

PROMPT_04_ROUTE_PASS_BUCKETS = (
    "addable_merge_safe_new_unrelated",
    "addable_merge_safe_distinct_follow_up",
    "addable_merge_safe_program_lineage",
)
PROMPT_04_OUTCOMES = set(PROMPT_04_ROUTE_PASS_BUCKETS)
PASS_SOURCE_DIVERSITY = {
    "PASS_MULTI_SOURCE",
    "PASS_OFFICIAL_OR_PRIMARY_SINGLE_SOURCE_EXCEPTION",
}
PASS_RELATION_TYPES = {
    "new_unrelated_event",
    "distinct_follow_up",
    "program_lineage",
}

ITEM_REQUIRED = {
    "A": [
        "spec_id", "strict_pass_gate", "execution_anchor_type", "baseline_relation",
        "related_prepass", "date_role", "selection_policy_version", "selection_route",
        "execution_credibility_gate", "independent_cardability_gate", "anchor_classes",
        "decision_news_value_score", "decision_value_breakdown",
        "decision_value_classification", "publication_urgency",
        "systemic_scale_denominator", "denominator_gap", "prior_state",
        "new_verified_fact", "changed_judgment", "uncertainty_resolved",
        "remaining_uncertainty", "incremental_information",
        "baseline_expectation_changed", "decision_relevance",
        "evidence_needed_for_stage_b", "next_confirmation_points",
        "structural_non_execution_reason", "why_execution_event_not_required",
        "technology_evidence_level", "policy_stage", "novelty_cap_basis",
    ],
    "B": ["source_spec_id", "fact_sources", "related_evidence_review", "date_role"],
    "C": ["source_spec_id", "fact_sources", "related_lineage", "date_role"],
    "0.4": ["source_spec_id", "event_fingerprint", "related_lineage", "addability_outcome"],
    "0.5": [
        "source_spec_id", "source_diversity_status", "source_discovery_ledger",
        "related_lineage", "date_role",
    ],
    "0.6": [
        "source_spec_id", "content_enriched", "language_terminology_polished",
        "related_lineage", "date_role", "source_diversity_status",
    ],
    "0.7": [
        "source_spec_id", "final_qc_gates", "related_lineage",
        "source_diversity_status",
    ],
    "0.8": [
        "id", "source_spec_id", "related_lineage", "date_role",
        "source_diversity_status", "merge_prep",
    ],
}


def item_marker(item):
    if _updates.is_published_update(item):
        return ("update_spec_id", str(item.get("update_spec_id")))
    identifier = item.get("id") or item.get("source_spec_id") or item.get("spec_id")
    if identifier:
        return ("id", str(identifier))
    return ("value", json.dumps(item, ensure_ascii=False, sort_keys=True))


def _bucket_items(payload, bucket):
    value = payload.get(bucket)
    if isinstance(value, dict):
        return [value]
    if isinstance(value, list):
        return [item for item in value if isinstance(item, dict)]
    return []


def collect_items(payload, stage):
    # Preserve every emitted row. Duplicate candidate identities are not a
    # normalization concern: they are contradictory stage outcomes and must be
    # surfaced by the production checker rather than silently discarded.
    items = []
    for bucket in BUCKETS.get(stage, []):
        items.extend(_bucket_items(payload, bucket))
    if stage == "C":
        for bucket in ("support_source_only", "deferred_review_pool"):
            items.extend(row for row in _bucket_items(payload, bucket) if _updates.is_published_update(row))
    return items


def bucket_item_count(payload, bucket):
    return len(_bucket_items(payload, bucket))


def _pass_marker(value):
    if value == "PASS" or value is True:
        return True
    if isinstance(value, dict):
        return value.get("status") == "PASS"
    return False


def _non_empty_object(value):
    return isinstance(value, dict) and bool(value)


def _non_empty_string(value):
    return isinstance(value, str) and bool(value.strip())


VISIBLE_COPY_FIELDS = _content_core.VISIBLE_COPY_FIELDS
DENSITY_DIMENSIONS = _content_core.DENSITY_DIMENSIONS
CONTENT_BASELINE_STRATEGY = _content_core.CONTENT_BASELINE_STRATEGY
PROMPT_06_PATH = "docs/llm_prompts/v1/08_PROMPT_0_6_Content_Polish.md"
PRESENTATION_HTML_TAG_RE = _content_core.PRESENTATION_HTML_TAG_RE


def _prompt_06_version(item):
    if not isinstance(item, dict):
        return None
    for key in ("prompt_provenance_0_6", "prompt_provenance"):
        provenance = item.get(key)
        if not isinstance(provenance, dict):
            continue
        version = provenance.get("prompt_version")
        if isinstance(version, str) and version.startswith("PROMPT_0_6_"):
            return version
    return None


def _requires_v5_content_audit(item, locked_prompt_version=None):
    # Historical V4 exemptions are authoritative only when resolved from the
    # locked base commit. Row/artifact self-declarations without that lock must
    # remain on the current fail-closed V5 contract.
    version = locked_prompt_version
    return not (isinstance(version, str) and version.startswith("PROMPT_0_6_V4_"))


def _extract_prompt_06_version(text):
    if not isinstance(text, str):
        return None
    match = re.search(r"\*\*Version:\*\*\s*`?([^\s`]+)", text)
    return match.group(1).strip() if match else None


def _artifact_locked_prompt_06_version(payload):
    provenance = payload.get("prompt_provenance") if isinstance(payload, dict) else None
    declared = provenance.get("prompt_version") if isinstance(provenance, dict) else None
    if isinstance(payload, dict) and "base_main_commit_sha" in payload:
        base = payload.get("base_main_commit_sha")
        if not isinstance(base, str) or not re.fullmatch(r"[0-9a-fA-F]{40}", base):
            return None, declared, f"locked Prompt 0.6 base_main_commit_sha is malformed: {base!r}"
        proc = subprocess.run(
            ["git", "-C", _REPO_ROOT, "show", f"{base}:{PROMPT_06_PATH}"],
            text=True, capture_output=True,
        )
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or "git show failed").strip()
            return None, declared, f"locked Prompt 0.6 cannot be read at {base}: {detail[:240]}"
        locked = _extract_prompt_06_version(proc.stdout)
        if not locked:
            return None, declared, f"locked Prompt 0.6 version marker missing at {base}:{PROMPT_06_PATH}"
        return locked, declared, None
    if isinstance(declared, str) and declared.startswith("PROMPT_0_6_V4_"):
        return None, declared, "historical V4 exemption requires a readable locked base_main_commit_sha"
    return None, declared, None


_strip_paired_presentation_markup = _content_core._strip_paired_presentation_markup


_normalize_text = _content_core._normalize_text


_normalized_visible_value = _content_core._normalized_visible_value


# Compatibility names share one local authority implementation.
_source_supported_visible_fields = _content_binding._source_supported_visible_fields
_evidence_tokens = _content_binding._evidence_tokens
_add_evidence_support = _content_binding._add_evidence_tokens


def _row_evidence_token_support(item):
    # Row-local policy parity only; this does NOT attest to locked upstream
    # authority, actual field delta or operation/source preservation.
    return _content_binding._row_evidence_token_support(item)


_visible_value_text = _content_core._visible_value_text


def _mapped_dimension_signal_counts(item, dimension, fields):
    counts = Counter()
    for field in fields:
        counts.update(
            _content_binding._signal_counter(
                dimension,
                _visible_value_text(_normalized_visible_value(field, item.get(field))),
            )
        )
    return counts


def _mapped_dimension_signals(item, dimension, fields):
    return set(_mapped_dimension_signal_counts(item, dimension, fields))


def _dimension_evidence_findings(item, density, scope, true_dimensions):
    findings = []
    mapping = density.get("dimension_evidence")
    if not isinstance(mapping, dict) or set(mapping) != set(true_dimensions):
        findings.append(_field_finding(
            scope,
            "content_enrichment_audit.density_audit.dimension_evidence",
            f"exact mapping for true dimensions {sorted(true_dimensions)}",
            mapping,
            "zero-delta exception must bind every claimed density dimension to visible copy and evidence",
        ))
        return findings

    evidence_context = _content_core.ResolvedEvidenceContext.from_maps(
        scope="local_row", support=_row_evidence_token_support(item),
        texts=_content_binding._row_evidence_token_texts(item),
        packages=_content_binding._row_evidence_token_packages(item),
    )
    evidence_support, evidence_texts, evidence_packages = evidence_context.legacy_maps()
    evidence_texts = _content_core.comparison_texts(item, evidence_texts)
    if not evidence_support:
        findings.append(_field_finding(
            scope,
            "content_enrichment_audit.density_audit.dimension_evidence",
            "references resolvable against fact_sources/source_discovery/claim coverage",
            mapping,
            "zero-delta exception requires concrete upstream evidence tokens",
        ))
        return findings

    for name in true_dimensions:
        entry = mapping.get(name)
        if not isinstance(entry, dict):
            findings.append(_field_finding(
                scope, f"content_enrichment_audit.density_audit.dimension_evidence.{name}",
                "object", entry, "dimension evidence must be structured",
            ))
            continue
        fields = entry.get("fields")
        valid_field_entries = (
            isinstance(fields, list)
            and bool(fields)
            and all(isinstance(field, str) for field in fields)
        )
        if not valid_field_entries or len(fields) != len(set(fields)) \
                or any(field not in VISIBLE_COPY_FIELDS for field in fields):
            findings.append(_field_finding(
                scope, f"content_enrichment_audit.density_audit.dimension_evidence.{name}.fields",
                f"non-empty unique subset of {list(VISIBLE_COPY_FIELDS)}", fields,
                "each claimed dimension must name the concrete visible field(s) that express it",
            ))
        else:
            empty_refs = [field for field in fields if _normalized_visible_value(field, item.get(field)) is None]
            if empty_refs:
                findings.append(_field_finding(
                    scope, f"content_enrichment_audit.density_audit.dimension_evidence.{name}.fields",
                    "only non-empty governed visible fields", fields,
                    f"dimension evidence references empty/missing fields {empty_refs}",
                ))
            elif not _mapped_dimension_signals(item, name, fields):
                findings.append(_field_finding(
                    scope, f"content_enrichment_audit.density_audit.dimension_evidence.{name}.fields",
                    "mapped visible text expressing the claimed Deep Summary dimension", fields,
                    "dimension is claimed but not expressed by any mapped governed field",
                ))
        refs = entry.get("evidence_refs")
        if not isinstance(refs, list) or not refs or any(not _non_empty_string(x) for x in refs):
            findings.append(_field_finding(
                scope, f"content_enrichment_audit.density_audit.dimension_evidence.{name}.evidence_refs",
                "non-empty evidence refs", refs,
                "each claimed dimension must bind to concrete upstream evidence",
            ))
        else:
            normalized_refs = [x.strip() for x in refs]
            if len(normalized_refs) != len(set(normalized_refs)):
                findings.append(_field_finding(
                    scope, f"content_enrichment_audit.density_audit.dimension_evidence.{name}.evidence_refs",
                    "unique normalized evidence refs", refs,
                    "duplicate evidence refs can double-count the same quote/claim",
                ))
            alias_duplicates = _content_binding._duplicate_evidence_ref_aliases(
                normalized_refs, evidence_packages
            )
            if alias_duplicates:
                findings.append(_field_finding(
                    scope, f"content_enrichment_audit.density_audit.dimension_evidence.{name}.evidence_refs",
                    "one reference per resolved source/evidence package", alias_duplicates,
                    "source-id/URL aliases must not double-count one quote/claim package",
                ))
            unknown = [x for x in normalized_refs if x not in evidence_support]
            if unknown:
                findings.append(_field_finding(
                    scope, f"content_enrichment_audit.density_audit.dimension_evidence.{name}.evidence_refs",
                    "refs present in fact_sources/source_discovery/claim coverage", unknown,
                    "dimension evidence contains unbound references",
                ))
            if valid_field_entries and all(field in VISIBLE_COPY_FIELDS for field in fields):
                shape_issues = _content_core.field_evidence_ref_issues(entry)
                if shape_issues:
                    findings.extend(issue.as_finding(scope) for issue in shape_issues)
                    continue
                field_refs = _content_core.dimension_field_refs(entry)
                unsupported = {
                    ref: sorted(field for field in fields if ref in field_refs[field]
                                and field not in evidence_support.get(ref, set()))
                    for ref in normalized_refs
                    if ref in evidence_support and any(
                        ref in field_refs[field] and field not in evidence_support.get(ref, set())
                        for field in fields)
                }
                if unsupported:
                    findings.append(_field_finding(
                        scope, f"content_enrichment_audit.density_audit.dimension_evidence.{name}.evidence_refs",
                        "refs authorized for every assigned mapped visible field", unsupported,
                        "dimension evidence cites sources that do not support the mapped visible fields",
                    ))
                findings.extend(issue.as_finding(scope) for issue in
                    _content_binding._dimension_evidence_grounding_issues(
                        name, entry, item, evidence_texts, evidence_packages,
                        no_change=item.get("content_enrichment_audit", {}).get("no_change_required") is True,
                    ))
    return findings


def _standalone_changed_factual_findings(item, scope):
    audit = item.get("content_enrichment_audit")
    if not isinstance(audit, dict):
        return []
    changed = audit.get("changed_fields")
    if not isinstance(changed, list) or not changed:
        return []
    density = audit.get("density_audit")
    mapping = density.get("dimension_evidence") if isinstance(density, dict) else {}
    evidence_context = _content_core.ResolvedEvidenceContext.from_maps(
        scope="local_row", support=_row_evidence_token_support(item),
        texts=_content_binding._row_evidence_token_texts(item),
        packages=_content_binding._row_evidence_token_packages(item),
    )
    _, evidence_texts, evidence_packages = evidence_context.legacy_maps()
    evidence_texts = _content_core.comparison_texts(item, evidence_texts)
    findings = []
    for field in changed:
        if field not in VISIBLE_COPY_FIELDS:
            continue
        refs = []
        if isinstance(mapping, dict):
            for entry in mapping.values():
                if not isinstance(entry, dict) or field not in (entry.get("fields") or []):
                    continue
                if _content_core.field_evidence_ref_issues(entry):
                    continue
                for ref in _content_core.dimension_field_refs(entry).get(field, []):
                    if _non_empty_string(ref) and ref.strip() not in refs:
                        refs.append(ref.strip())
        refs = _content_binding._unique_evidence_refs_by_identity(refs, evidence_packages)
        visible_text = _visible_value_text(_normalized_visible_value(field, item.get(field)))
        visible = _content_binding._factual_claim_counter(visible_text)
        visible_relations = _content_binding._factual_predicate_subject_counter(visible_text)
        if not visible and not visible_relations:
            continue
        grounded = Counter()
        grounded_relations = Counter()
        for ref in refs:
            for text in evidence_texts.get(ref, []):
                grounded.update(_content_binding._factual_claim_counter(text))
                grounded_relations.update(_content_binding._factual_predicate_subject_counter(text))
        missing = visible - grounded
        if missing:
            finding = _field_finding(
                scope, field, "all factual identity/predicate tokens in a changed field grounded by its assigned verified evidence",
                dict(missing),
                "standalone 0.6 cannot certify a changed visible field containing factual claims absent from its assigned verified evidence",
            )
            finding["rule_id"] = "C06.GROUNDING.FIELD_IDENTITY"
            findings.append(finding)
        missing_relations = visible_relations - grounded_relations
        if missing_relations:
            diagnostic = {str(key): value for key, value in missing_relations.items()}
            finding = _field_finding(
                scope, field, "all factual subject/predicate/argument relations in a changed field grounded by its assigned verified evidence",
                diagnostic,
                "standalone 0.6 cannot certify a changed visible field whose factual relations are absent from its assigned verified evidence",
            )
            finding["rule_id"] = "C06.GROUNDING.FIELD_RELATION"
            findings.append(finding)
    return findings


def _content_enrichment_audit_findings(item, scope):
    findings = [issue.as_finding(scope) for issue in _content_core.quantity_coverage_issues(item)]
    audit = item.get("content_enrichment_audit")
    if not _non_empty_object(audit):
        return [_field_finding(
            scope, "content_enrichment_audit", "non-empty structured audit", audit,
            "0.6 V5+ content_enriched=true requires a machine-checkable enrichment audit",
        )]

    if audit.get("baseline_strategy") != CONTENT_BASELINE_STRATEGY:
        findings.append(_field_finding(
            scope, "content_enrichment_audit.baseline_strategy", CONTENT_BASELINE_STRATEGY,
            audit.get("baseline_strategy"),
            "0.6 must use the governed nearest-upstream visible-copy baseline",
        ))

    changed = audit.get("changed_fields")
    changed_valid = isinstance(changed, list) and all(field in VISIBLE_COPY_FIELDS for field in changed) \
        and len(changed) == len(set(changed))
    if not changed_valid:
        findings.append(_field_finding(
            scope, "content_enrichment_audit.changed_fields",
            f"unique subset of {list(VISIBLE_COPY_FIELDS)}", changed,
            "declared visible-copy changes must use only governed content fields",
        ))

    if changed_valid and changed:
        empty_changed = [
            field for field in changed
            if _normalized_visible_value(field, item.get(field)) is None
        ]
        if empty_changed:
            findings.append(_field_finding(
                scope, "content_enrichment_audit.changed_fields",
                "declared changed fields with non-empty normalized visible copy",
                empty_changed,
                "removal/null/empty/format-only values cannot be certified as changed content",
            ))

    no_change = audit.get("no_change_required")
    if not isinstance(no_change, bool):
        findings.append(_field_finding(
            scope, "content_enrichment_audit.no_change_required", "boolean", no_change,
            "0.6 must explicitly attest whether an unchanged-copy exception is being used",
        ))
    elif changed_valid:
        if not changed and no_change is not True:
            findings.append(_field_finding(
                scope, "content_enrichment_audit.no_change_required", True, no_change,
                "an empty declared delta must use the explicit no-change exception",
            ))
        if changed and no_change is not False:
            findings.append(_field_finding(
                scope, "content_enrichment_audit.no_change_required", False, no_change,
                "a declared visible-copy delta cannot simultaneously claim no_change_required",
            ))

    density = audit.get("density_audit")
    if not _non_empty_object(density):
        findings.append(_field_finding(
            scope, "content_enrichment_audit.density_audit", "non-empty structured audit", density,
            "0.6 passing content requires a Deep Summary density audit",
        ))
        return findings

    findings.extend(issue.as_finding(scope) for issue in _content_core.density_policy_issues(
        density, no_change=changed_valid and not changed and no_change is True,
    ))
    dimensions = density.get("dimensions")
    valid_dimensions = (
        isinstance(dimensions, dict) and set(dimensions) == set(DENSITY_DIMENSIONS)
        and all(isinstance(dimensions[name], bool) for name in DENSITY_DIMENSIONS)
    )
    true_dimensions = [name for name in DENSITY_DIMENSIONS if dimensions[name]] if valid_dimensions else []

    if changed_valid and not changed and no_change is True:
        if not _non_empty_string(audit.get("no_change_reason")):
            findings.append(_field_finding(
                scope, "content_enrichment_audit.no_change_reason",
                "non-empty reason", audit.get("no_change_reason"),
                "zero-delta exception requires an explicit reason",
            ))
        if valid_dimensions:
            findings.extend(_dimension_evidence_findings(item, density, scope, true_dimensions))

    if changed_valid and changed and no_change is False and valid_dimensions:
        if true_dimensions:
            findings.extend(_dimension_evidence_findings(item, density, scope, true_dimensions))
            mapping = density.get("dimension_evidence")
            if isinstance(mapping, dict):
                bound_changed = {
                    field
                    for entry in mapping.values()
                    if isinstance(entry, dict) and isinstance(entry.get("fields"), list)
                    for field in entry.get("fields", [])
                    if isinstance(field, str) and field in changed
                }
                if not bound_changed:
                    findings.append(_field_finding(
                        scope, "content_enrichment_audit.density_audit.dimension_evidence",
                        "at least one true dimension bound to a declared changed field",
                        mapping,
                        "terminology/format-only string deltas cannot satisfy substantive content enrichment",
                    ))
    findings.extend(_standalone_changed_factual_findings(item, scope))
    return findings


def _top_level_gate_finding(stage, field, value):
    expected = STAGE_TOP_LEVEL_EXPECTED.get(stage, {}).get(field)
    if expected is not None:
        if expected == "PASS":
            if _pass_marker(value):
                return None
        elif value == expected:
            return None
        return {
            "scope": "top_level",
            "field": field,
            "expected": expected,
            "actual": value,
            "message": "stage-specific production gate must carry its passing value",
        }

    if stage == "0.8" and field == "github_main_sync_gate":
        if isinstance(value, dict) and value.get("status") == "PASS" \
                and value.get("baseline_locked") is True \
                and value.get("main_unchanged_since_locked_preflight") is True \
                and value.get("silent_rebase_performed") is False:
            return None
        return {
            "scope": "top_level",
            "field": field,
            "expected": "structured PASS with baseline_locked/main_unchanged true and silent_rebase false",
            "actual": value,
            "message": "0.8 github/main synchronization gate requires the structured production proof",
        }

    if stage == "0.8" and field == "lineage_merge_gate":
        if isinstance(value, dict) \
                and value.get("final_qc_lineage_passed") is True \
                and value.get("anchor_path_lineage_passed") is True \
                and value.get("github_ready_allowed") is True \
                and value.get("anchor_path_hold_count") == 0:
            return None
        return {
            "scope": "top_level",
            "field": field,
            "expected": "structured passing lineage merge gate with zero holds",
            "actual": value,
            "message": "0.8 lineage merge gate requires the structured zero-hold production proof",
        }
    return None


def _field_finding(scope, field, expected, actual, message):
    return {
        "scope": scope,
        "field": field,
        "expected": expected,
        "actual": actual,
        "message": message,
    }


def _related_lineage_findings(item, scope):
    findings = []
    lineage = item.get("related_lineage")
    if not _non_empty_object(lineage):
        return [_field_finding(scope, "related_lineage", "non-empty object with status=PASS", lineage,
                               "passing downstream item requires a concrete Related lineage decision")]
    if lineage.get("status") != "PASS":
        findings.append(_field_finding(scope, "related_lineage.status", "PASS", lineage.get("status"),
                                       "passing downstream item cannot carry blocked/unresolved Related lineage"))
    relation_type = lineage.get("relation_type")
    if relation_type not in PASS_RELATION_TYPES:
        findings.append(_field_finding(scope, "related_lineage.relation_type", sorted(PASS_RELATION_TYPES), relation_type,
                                       "passing new-card lineage must use a publishable canonical relation type"))
    related_ids = lineage.get("related_ids")
    if not isinstance(related_ids, list) or any(not _non_empty_string(value) for value in related_ids):
        findings.append(_field_finding(scope, "related_lineage.related_ids", "array of production/candidate IDs", related_ids,
                                       "Related lineage targets must use an array representation"))
    elif relation_type == "new_unrelated_event" and related_ids:
        findings.append(_field_finding(scope, "related_lineage.related_ids", [], related_ids,
                                       "new_unrelated_event must not carry Related targets"))
    elif relation_type in {"distinct_follow_up", "program_lineage"} and not related_ids:
        findings.append(_field_finding(scope, "related_lineage.related_ids", "non-empty predecessor/program target array", related_ids,
                                       "follow-up/program lineage requires a direct target"))
    return findings


def _item_value_findings(stage, item, scope, locked_prompt_version=None):
    findings = []
    if stage != "A" and not _updates.is_published_update(item) and not _non_empty_string(item.get("source_spec_id")):
        findings.append(_field_finding(scope, "source_spec_id", "non-empty string", item.get("source_spec_id"),
                                       "passing downstream item must preserve candidate identity"))

    if stage in {"B", "C"}:
        fact_sources = item.get("fact_sources")
        if not isinstance(fact_sources, list) or not fact_sources or any(not isinstance(row, dict) for row in fact_sources):
            findings.append(_field_finding(scope, "fact_sources", "non-empty array of source objects", fact_sources,
                                           "passing evidence/fact-safe item requires body-level evidence records"))

    if stage == "B":
        review = item.get("related_evidence_review")
        if not _non_empty_object(review):
            findings.append(_field_finding(scope, "related_evidence_review", "non-empty object with status=PASS", review,
                                           "Stage B passing draft requires resolved Related evidence review"))
        elif review.get("status") != "PASS":
            findings.append(_field_finding(scope, "related_evidence_review.status", "PASS", review.get("status"),
                                           "Stage B passing draft requires the canonical resolved Related review status"))
        if not _non_empty_object(item.get("date_role")):
            findings.append(_field_finding(scope, "date_role", "non-empty object", item.get("date_role"),
                                           "Stage B passing draft requires a concrete date-role decision"))

    if stage in {"C", "0.4", "0.5", "0.6", "0.7", "0.8"}:
        findings.extend(_related_lineage_findings(item, scope))

    if stage in {"C", "0.5", "0.6", "0.7", "0.8"} and not _non_empty_object(item.get("date_role")):
        findings.append(_field_finding(scope, "date_role", "non-empty object", item.get("date_role"),
                                       "passing downstream item requires a concrete date-role decision"))

    if stage == "0.4":
        fingerprint = item.get("event_fingerprint")
        if not (_non_empty_object(fingerprint) or _non_empty_string(fingerprint)):
            findings.append(_field_finding(scope, "event_fingerprint", "non-empty object or string", fingerprint,
                                           "0.4 addability PASS requires a concrete event fingerprint"))

    if stage in {"0.5", "0.6", "0.7", "0.8"}:
        source_status = item.get("source_diversity_status")
        if source_status not in PASS_SOURCE_DIVERSITY:
            findings.append(_field_finding(scope, "source_diversity_status", sorted(PASS_SOURCE_DIVERSITY), source_status,
                                           "passing downstream bucket cannot carry HOLD/FAIL source-diversity state"))

    if stage == "0.5" and not isinstance(item.get("source_discovery_ledger"), list):
        findings.append(_field_finding(scope, "source_discovery_ledger", "array", item.get("source_discovery_ledger"),
                                       "0.5 passing item must preserve the source-discovery ledger"))

    if stage == "0.6":
        for field in ("content_enriched", "language_terminology_polished"):
            if item.get(field) is not True:
                findings.append(_field_finding(scope, field, True, item.get(field),
                                               "combined 0.6 passing bucket requires both component attestations=true"))
        declared_prompt_version = _prompt_06_version(item)
        if locked_prompt_version is not None and declared_prompt_version is not None \
                and declared_prompt_version != locked_prompt_version:
            findings.append(_field_finding(
                scope, "prompt_provenance_0_6.prompt_version", locked_prompt_version,
                declared_prompt_version,
                "item-level Prompt 0.6 version must match the locked artifact/base contract",
            ))
        if _requires_v5_content_audit(item, locked_prompt_version=locked_prompt_version):
            findings.extend(_content_enrichment_audit_findings(item, scope))

    if stage == "0.7":
        gates = item.get("final_qc_gates")
        if not _non_empty_object(gates):
            findings.append(_field_finding(scope, "final_qc_gates", "non-empty object", gates,
                                           "publish_ready requires recorded Final-QC gate results"))
        elif "status" in gates and not _pass_marker(gates.get("status")):
            findings.append(_field_finding(scope, "final_qc_gates.status", "PASS", gates.get("status"),
                                           "publish_ready cannot carry a non-passing final_qc_gates status"))

    if stage == "0.8":
        if not _non_empty_string(item.get("id")):
            findings.append(_field_finding(scope, "id", "final production ID", item.get("id"),
                                           "github_merge_ready item requires its final production ID"))
        merge_prep = item.get("merge_prep")
        if not _non_empty_object(merge_prep):
            findings.append(_field_finding(scope, "merge_prep", "non-empty object", merge_prep,
                                           "github_merge_ready item requires concrete merge-prep results"))
        elif "status" in merge_prep and not _pass_marker(merge_prep.get("status")):
            findings.append(_field_finding(scope, "merge_prep.status", "PASS", merge_prep.get("status"),
                                           "github_merge_ready item cannot carry a failing merge-prep status"))

    return findings


def formal_run_binding_findings(payload, stage, binding):
    """Optional early check against a separately locked formal run envelope."""
    if not isinstance(binding, dict):
        return [{"scope": "top_level", "field": "formal_run_binding", "message": "locked binding must be a JSON object"}]
    findings = []
    declared = payload.get("stage")
    if not isinstance(declared, str) or declared.strip().lower() not in DECLARED_STAGE_ALIASES[stage]:
        findings.append({"scope": "top_level", "field": "stage", "expected": stage, "actual": payload.get("stage"), "message": "formal stage must be explicit and exact"})
    for key in ("run_id", "base_main_commit_sha", "base_full_blob_sha"):
        expected = binding.get(key)
        valid = isinstance(expected, str) and bool(expected.strip()) and expected == expected.strip()
        if key != "run_id":
            valid = valid and bool(re.fullmatch(r"[0-9a-f]{40}", expected))
        if not valid or payload.get(key) != expected:
            findings.append({"scope": "top_level", "field": key, "expected": expected, "actual": payload.get(key), "message": "missing/invalid or mismatched locked formal run binding"})
    return findings


def _route_top_level_fields(payload, stage):
    """Require selection guards only for the route that they actually govern."""
    fields = list(STAGE_TOP_LEVEL[stage])
    items = collect_items(payload, stage)
    has_updates = native_update_declared(payload) if stage == "B" else bool(payload.get("update_specs")) or any(_updates.is_published_update(row) for row in items)
    has_new = bool(payload.get("strict_passed_spec")) or any(not _updates.is_published_update(row) for row in items)
    if has_updates and stage in {"B", "C"}:
        if not has_new:
            omitted = {"strict_gate_metadata_preserved", "execution_anchor_metadata_preserved"} if stage == "B" else {"strict_gate_acceptance_guard_applied"}
            fields = [field for field in fields if field not in omitted]
        fields.append("update_spec_binding_preserved" if stage == "B" else "update_acceptance_guard_applied")
    return fields


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=sorted(STAGE_TOP_LEVEL))
    parser.add_argument("input")
    parser.add_argument("--formal-run-binding", help="separately locked run envelope JSON; required by new formal-run stage prompts")
    args = parser.parse_args()

    payload = json.loads(Path(args.input).read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        print("input must be a JSON object", file=sys.stderr)
        return 2

    findings = []
    route_findings = native_accounting_findings(payload) if args.stage == "B" else native_c_alias_findings(payload) if args.stage == "C" else []
    for message in route_findings:
        findings.append({"scope": "top_level", "contract": "published_update_accounting", "message": message})
    if args.formal_run_binding:
        try:
            binding = json.loads(Path(args.formal_run_binding).read_text(encoding="utf-8"))
            findings.extend(formal_run_binding_findings(payload, args.stage, binding))
        except (OSError, ValueError) as exc:
            findings.append({"scope": "top_level", "field": "formal_run_binding", "message": str(exc)})
    declared_stage = payload.get("stage")
    if declared_stage is not None:
        if not isinstance(declared_stage, str) or declared_stage.strip().lower() not in DECLARED_STAGE_ALIASES[args.stage]:
            findings.append({
                "scope": "top_level",
                "field": "stage",
                "expected": sorted(DECLARED_STAGE_ALIASES[args.stage]),
                "actual": declared_stage,
                "message": "declared repair/revise or mismatched stage cannot substitute for the requested ordinary stage exit",
            })

    if args.stage == "0.8" and payload.get("status") not in {"PASS", "GITHUB_MERGE_READY"}:
        findings.append(_field_finding("top_level", "status", ["PASS", "GITHUB_MERGE_READY"], payload.get("status"),
                                       "0.8 merge-prep artifact must itself be passing"))

    for field in _route_top_level_fields(payload, args.stage):
        if field not in payload:
            findings.append({"scope": "top_level", "field": field})
            continue
        if field in {"update_spec_binding_preserved", "update_acceptance_guard_applied"} and payload[field] is not True:
            findings.append(_field_finding("top_level", field, True, payload[field], "published update route binding must pass"))
            continue
        gate_finding = _top_level_gate_finding(args.stage, field, payload[field])
        if gate_finding:
            findings.append(gate_finding)

    locked_prompt_version = None
    if args.stage in {"0.5", "0.6"}:
        locked_prompt_version, declared_artifact_prompt_version, prompt_resolution_error = _artifact_locked_prompt_06_version(payload)
        if prompt_resolution_error:
            findings.append(_field_finding(
                "top_level", "base_main_commit_sha",
                "readable locked Prompt 0.6 with version marker",
                payload.get("base_main_commit_sha"),
                prompt_resolution_error,
            ))
            locked_prompt_version = "UNRESOLVED_LOCKED_PROMPT_FAIL_CLOSED"
        if args.stage == "0.6" and locked_prompt_version is not None and isinstance(declared_artifact_prompt_version, str) \
                and declared_artifact_prompt_version != locked_prompt_version:
            findings.append(_field_finding(
                "top_level", "prompt_provenance.prompt_version", locked_prompt_version,
                declared_artifact_prompt_version,
                "artifact Prompt 0.6 version must match the prompt stored at the locked base when that commit is available",
            ))

    items = collect_items(payload, args.stage)
    if args.stage == "A":
        for message in _updates.validate_update_specs(dict(payload, stage="A")):
            findings.append({"scope": "top_level", "contract": "published_update", "message": message})
    elif args.stage == "B":
        for message in _updates.validate_update_specs(payload):
            findings.append({"scope": "top_level", "contract": "published_update", "message": message})
    marker_counts = {}
    for item in items:
        marker = item_marker(item)
        marker_counts[marker] = marker_counts.get(marker, 0) + 1
    for marker, count in marker_counts.items():
        if count > 1:
            findings.append({
                "scope": marker[1],
                "field": "duplicate_stage_item_identity",
                "actual": count,
                "message": "the same candidate/item identity cannot appear more than once in a stage artifact",
            })

    if args.stage in {"A", "0.5", "0.6", "0.7", "0.8"} and not items:
        findings.append({"scope": "top_level", "field": f"non_empty_{BUCKETS[args.stage][0]}"})

    if args.stage == "0.4":
        route_specific_count = sum(bucket_item_count(payload, bucket) for bucket in PROMPT_04_ROUTE_PASS_BUCKETS)
        if route_specific_count and not items:
            findings.append({
                "scope": "top_level",
                "field": "addable_merge_safe",
                "message": "route-specific passing buckets cannot substitute for addable_merge_safe[]",
            })

    accepted_c_markers = {item_marker(item) for item in _bucket_items(payload, "accepted_fact_safe")}
    for index, item in enumerate(items):
        native_update = _updates.is_published_update(item)
        item_id = item.get("update_spec_id") if native_update else item.get("id") or item.get("source_spec_id") or item.get("spec_id")
        required = ITEM_REQUIRED.get(args.stage, [])
        if native_update:
            required = [] if args.stage == "A" else [field for field in required if field != "source_spec_id"]
            for message in _updates.update_identity_findings(item, str(item_id or "update row")):
                findings.append({"scope": item_id, "contract": "published_update", "message": message})
            if args.stage != "A" and not isinstance(item.get("card_after"), dict):
                findings.append({"scope": item_id, "field": "card_after", "message": "published update requires the complete proposed canonical card"})
        for field in required:
            if field not in item:
                findings.append({"scope": item_id, "field": field})
        if args.stage == "A" and not native_update:
            v4_messages: list[str] = []
            validate_stage_a_v4_spec(item, index, v4_messages, require_contract=True)
            validate_stage_a_v4_hardening(item, index, v4_messages, require_contract=True)
            for message in v4_messages:
                findings.append({
                    "scope": item_id,
                    "contract": "stage_a_v4",
                    "message": message,
                })
        expected_outcomes = {"update_merge_safe"} if native_update else PROMPT_04_OUTCOMES
        if args.stage == "0.4" and item.get("addability_outcome") not in expected_outcomes:
            findings.append({
                "scope": item_id,
                "field": "addability_outcome",
                "message": "must be a validator-bound addable_merge_safe route",
            })

        # Stage C artifacts also contain revise/rejected rows. Only
        # accepted_fact_safe is a passing bucket; every other stage bucket here
        # is itself the passing bucket consumed by the formal chain.
        if args.stage != "A" and (args.stage != "C" or item_marker(item) in accepted_c_markers):
            findings.extend(_item_value_findings(
                args.stage, item, item_id, locked_prompt_version=locked_prompt_version
            ))
            if args.stage == "0.5" and locked_prompt_version is not None \
                    and not locked_prompt_version.startswith("PROMPT_0_6_V4_"):
                try:
                    _content_binding.validate_v5_stage_05_handoff_row(item, str(item_id or "0.5 item"))
                except _content_binding.Blocked as exc:
                    findings.append({
                        "scope": item_id,
                        "contract": "v5_0_5_evidence_handoff",
                        "message": str(exc),
                    })

    result = {
        "status": "PASS" if not findings else "BLOCKED_STAGE_OUTPUT_SCHEMA_NONCOMPLIANT",
        "stage": args.stage,
        "item_count": len(items),
        "missing_count": len(findings),
        "findings": findings,
    }
    if args.stage == "0.6":
        result["validation_scope"] = {
            "mode": "stage_artifact_only",
            "not_verified": ["upstream_evidence_authority", "actual_visible_copy_delta", "materialized_operation"],
        }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
