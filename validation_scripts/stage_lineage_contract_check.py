#!/usr/bin/env python3
"""Authoritative Stage A V4 gate with frozen V3 machine compatibility behind it.

Current Stage A validation is fail-closed on the embedded V4 news-value contract.
The pre-V4 route/full-artifact validator chain is retained in
``stage_lineage_contract_check_v3_compat`` and still runs after V4 validation so
historical lineage, source-diversity, temporal and full-artifact protections are
not weakened. Historical tests/tools that intentionally exercise the old
contract must call ``check_stage_a_v3_compat`` explicitly; the active public
``check_stage_a`` entrypoint cannot be used to bypass V4 metadata.

The frozen V3 full-artifact checker contains historical document-presence
requirements. Those requirements are compatibility shape only: active authority
is derived from the lifecycle registry, and superseded/reference documents may
never be required or claimed as active Stage A authority. A private projection
is used only when invoking the frozen V3 checker; it is never emitted or
returned as a Stage A artifact.
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any, Mapping

_VALIDATION_DIR = Path(__file__).resolve().parent
_ROOT_DIR = _VALIDATION_DIR.parent
for _import_path in (_ROOT_DIR, _VALIDATION_DIR):
    _text = str(_import_path)
    if _text not in sys.path:
        sys.path.insert(0, _text)

from validation_scripts import stage_lineage_contract_check_v3_compat as _compat  # noqa: E402
from validation_scripts.stage_a_full_v3_completeness_review4943656188_final import (  # noqa: E402
    MANDATORY_STAGE_A_DOCS as _V3_MANDATORY_STAGE_A_DOCS,
)
from validation_scripts.stage_a_v4_contract import (  # noqa: E402
    POLICY_VERSION as STAGE_A_V4_SELECTION_POLICY_VERSION,
    validate_stage_a_v4_payload,
    validate_stage_a_v4_spec,
)
from validation_scripts.stage_a_v4_hardening import (  # noqa: E402
    validate_stage_a_v4_hardening,
    validate_stage_a_v4_hardening_payload,
)

# Preserve the historical public constants/helpers for downstream imports, then
# override only the active Stage A entrypoints below.
for _name in dir(_compat):
    if not _name.startswith("__"):
        globals()[_name] = getattr(_compat, _name)

_prior_validate_stage_a_spec = _compat.validate_stage_a_spec
_prior_check_stage_a = _compat.check_stage_a
_prior_check_stage_a_full = _compat.check_stage_a_full
_prior_check_stage_b = _compat.check_stage_b
_prior_check_stage_c = _compat.check_stage_c

from validation_scripts import published_update_contract as _updates
from validation_scripts.stage_b_evidence_gate import native_accounting_findings, native_update_declared
from validation_scripts.editorial_handoff_check import native_c_alias_findings

_REGISTRY_PATH = _ROOT_DIR / "docs/llm_prompts/v1/GOVERNANCE_LIFECYCLE_REGISTRY.json"
_ACTIVE_LIFECYCLE_KEYS = (
    "active_canonical",
    "active_named_prompts",
    "active_validator_contracts",
    "open_remediations",
    "activation_required_migrations",
)
_NONOPERATIVE_LIFECYCLE_KEYS = (
    "superseded",
    "reference_only",
    "completed_reference",
    "archived",
)
_REQUIRED_DOC_ARRAY_FIELDS = (
    "docs_expected",
    "docs_read_from_github_main",
)


def _nonempty_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _load_registry_authority() -> tuple[set[str], set[str], tuple[str, ...], list[str]]:
    """Return active/non-operative authority and the active V3-compat doc subset."""
    messages: list[str] = []
    try:
        registry = json.loads(_REGISTRY_PATH.read_text(encoding="utf-8"))
    except Exception as exc:  # pragma: no cover - normalized fail-closed path
        return set(), set(), (), [f"Stage A lifecycle registry cannot be loaded: {exc}"]
    if not isinstance(registry, Mapping):
        return set(), set(), (), ["Stage A lifecycle registry must be an object"]

    active: set[str] = set()
    nonoperative: set[str] = set()
    for key in _ACTIVE_LIFECYCLE_KEYS:
        values = registry.get(key, [])
        if not isinstance(values, list) or any(not _nonempty_text(value) for value in values):
            messages.append(f"Stage A lifecycle registry {key} must be an array of non-empty paths")
            continue
        if len(values) != len(set(values)):
            messages.append(f"Stage A lifecycle registry {key} contains duplicate paths")
        active.update(values)
    for key in _NONOPERATIVE_LIFECYCLE_KEYS:
        values = registry.get(key, [])
        if not isinstance(values, list) or any(not _nonempty_text(value) for value in values):
            messages.append(f"Stage A lifecycle registry {key} must be an array of non-empty paths")
            continue
        if len(values) != len(set(values)):
            messages.append(f"Stage A lifecycle registry {key} contains duplicate paths")
        nonoperative.update(values)

    overlap = sorted(active & nonoperative)
    if overlap:
        messages.append(
            "Stage A lifecycle registry classifies paths as both active and non-operative: "
            + ", ".join(overlap)
        )

    # The historical validator's dependency list is preserved as a compatibility
    # candidate set. Current mandatory authority is its intersection with the
    # active lifecycle registry; retired V3 policy/addendum files therefore
    # disappear automatically without weakening the remaining safeguards.
    unclassified_legacy = sorted(
        path for path in _V3_MANDATORY_STAGE_A_DOCS if path not in active and path not in nonoperative
    )
    if unclassified_legacy:
        messages.append(
            "Stage A historical dependency paths are unclassified by the lifecycle registry: "
            + ", ".join(unclassified_legacy)
        )
    active_required = tuple(path for path in _V3_MANDATORY_STAGE_A_DOCS if path in active)
    if not active_required:
        messages.append("Stage A active required-doc closure is empty")
    return active, nonoperative, active_required, messages


def _validate_active_required_docs(data: Mapping[str, Any]) -> list[str]:
    """Validate the persisted V4 required-doc claim against current authority."""
    active, nonoperative, mandatory, messages = _load_registry_authority()
    docs = data.get("required_docs_check")
    if not isinstance(docs, Mapping):
        messages.append("full Stage A artifact required_docs_check must be an object")
        return messages
    if docs.get("status") != "PASS":
        messages.append("full Stage A artifact required_docs_check.status must be PASS")

    for field in _REQUIRED_DOC_ARRAY_FIELDS:
        values = docs.get(field)
        if not isinstance(values, list):
            messages.append(f"full Stage A artifact required_docs_check.{field} must be an array")
            continue
        if any(not _nonempty_text(value) for value in values) or len(values) != len(set(values)):
            messages.append(
                f"full Stage A artifact required_docs_check.{field} must contain unique non-empty paths"
            )
            continue
        value_set = set(values)
        absent = sorted(set(mandatory) - value_set)
        if absent:
            messages.append(
                f"full Stage A artifact required_docs_check.{field} missing active mandatory documents: "
                + ", ".join(absent)
            )
        retired = sorted(value_set & nonoperative)
        if retired:
            messages.append(
                f"full Stage A artifact required_docs_check.{field} cannot claim superseded/reference authority: "
                + ", ".join(retired)
            )
        unknown = sorted(value_set - active - nonoperative)
        if unknown:
            messages.append(
                f"full Stage A artifact required_docs_check.{field} contains unregistered authority paths: "
                + ", ".join(unknown)
            )

    missing = docs.get("docs_missing_or_unreadable")
    if not isinstance(missing, list):
        messages.append(
            "full Stage A artifact required_docs_check.docs_missing_or_unreadable must be an array"
        )
    elif missing:
        messages.append(
            "full Stage A artifact required_docs_check.docs_missing_or_unreadable must be empty"
        )
    return messages


def _project_full_stage_a_for_v3_compat(data: Mapping[str, Any]) -> dict[str, Any]:
    """Translate validated active route labels for frozen, non-emitted shape checks.

    The source universe, decisions, strict rows/counts and update proposals are
    unchanged. The active update recommendation and source-prompt version have
    already passed their own route guard before this compatibility projection.
    """
    projected = copy.deepcopy(dict(data))
    if str(projected.get("stage", "")).lower() in {"a", "stage_a", "0.1"}:
        projected["stage"] = "stage_a"
    if projected.get("update_specs"):
        from validation_scripts import stage_a_full_v3_completeness_review4945668766 as provenance
        from validation_scripts import stage_a_full_v3_completeness_review4945466862 as pending
        projected["source_prompt_version"] = provenance._expected_source_prompt_version(projected)
        recommendation = projected["next_call_recommendation"]
        if projected.get("strict_passed_spec"):
            recommendation.update(recommended_next_call="Stage B r0", recommended_prompt_id="Prompt 0.2",
                                  recommended_input_universe="Stage A strict_passed_spec[] only")
            if "pending_reason" in recommendation:
                recommendation["pending_reason"] = pending._PENDING_FOLLOWUP_EXPECTED["pending_reason"]
        elif projected.get("candidate_review_pool"):
            recommendation.update(recommended_next_call="candidate_review_pool triage",
                                  recommended_prompt_id="separate review_pool promotion prompt, not Prompt 0.2",
                                  recommended_input_universe="Stage A candidate_review_pool[] only")
        elif projected.get("watchlist_context_pool"):
            recommendation.update(recommended_next_call="retrospective or watchlist context review",
                                  recommended_prompt_id="Prompt 1.1 or separate context review prompt",
                                  recommended_input_universe="watchlist_context_pool[] only, not Stage B")
        else:
            recommendation.update(recommended_next_call="retrospective", recommended_prompt_id="Prompt 1.1")
    docs = projected.get("required_docs_check")
    if not isinstance(docs, dict):
        return projected
    for field in _REQUIRED_DOC_ARRAY_FIELDS:
        values = docs.get(field)
        if not isinstance(values, list):
            continue
        projected_values = list(values)
        for path in _V3_MANDATORY_STAGE_A_DOCS:
            if path not in projected_values:
                projected_values.append(path)
        docs[field] = projected_values
    return projected


def _validate_update_research_recommendation(data):
    if not data.get("update_specs"):
        return []
    from validation_scripts import stage_a_full_v3_completeness_review4943878732 as legacy_next
    from validation_scripts import stage_a_full_v3_completeness_review4945466862 as pending
    messages = []
    summary = data.get("summary")
    summary = summary if isinstance(summary, dict) else {}
    specs = data["update_specs"]
    count = summary.get("update_spec_count")
    if type(count) is not int or count != len(specs):
        messages.append("full Stage A summary.update_spec_count must match the exact update_specs count")
    for field in legacy_next._NEXT_CALL_PASS_FIELDS:
        if data.get(field) != "PASS":
            messages.append(f"full Stage A {field} must be PASS before update research")
    if summary.get("ledger_matches_story_count") is not True:
        messages.append("full Stage A summary ledger_matches_story_count must be true before update research")
    rec = data.get("next_call_recommendation")
    if not isinstance(rec, dict):
        return messages + ["update research requires structured next_call_recommendation"]
    expected = {
        "recommended_next_call": "Stage B update research", "recommended_prompt_id": "Prompt 0.2",
        "recommended_input_universe": "Stage A strict_passed_spec[] and update_specs[] only" if data.get("strict_passed_spec") else "Stage A update_specs[] only",
    }
    for key, value in expected.items():
        if rec.get(key) != value:
            messages.append(f"update research next_call_recommendation.{key} must be {value}")
    if not _nonempty_text(rec.get("reason")):
        messages.append("update research recommendation requires a concrete reason")
    if "blocked_items_summary" not in rec or not isinstance(rec["blocked_items_summary"], (str, list, dict)):
        messages.append("update research recommendation requires blocked_items_summary")
    pending_work = bool(data.get("candidate_review_pool")) or any(
        type(summary.get(key)) is int and summary[key] > 0
        for key in ("TRIAGE_FILTERED_count", "newsletter_expanded_added_treasure_count"))
    if pending_work:
        for field, value in pending._PENDING_FOLLOWUP_EXPECTED.items():
            if field == "pending_reason":
                if not _nonempty_text(rec.get(field)):
                    messages.append("update research recommendation must preserve pending review/treasure reason")
            elif rec.get(field) != value:
                messages.append(f"update research recommendation must preserve pending review/treasure field {field}")
    try:
        raw = (_ROOT_DIR / "docs/llm_prompts/v1/01_PROMPT_0_1_Stage_A.md").read_bytes()
        text = raw.decode("utf-8")
        marker = re.search(r"\*\*Version:\*\*\s*`?([^\s`]+)", text)
        if not marker or data.get("source_prompt_version") != marker.group(1):
            messages.append("published update Stage A source_prompt_version must match the active canonical Stage A prompt")
        if data.get("source_prompt_sha256") != hashlib.sha256(raw).hexdigest():
            messages.append("published update Stage A source_prompt_sha256 must bind the exact active canonical Stage A prompt")
    except OSError:
        messages.append("published update Stage A canonical prompt cannot be read")
    return messages


def _prepare_v3_compat_payload(data: Mapping[str, Any], *, require_full: bool) -> tuple[Any, int | None]:
    """Enforce V4 authority first, then return a private V3 compatibility projection."""
    # A persisted ordinary Stage A artifact is always a completeness claim.  A
    # caller-controlled collection of subset flags must never turn it back into
    # a route-only payload: doing so skips the frozen full-artifact checks for
    # the required-document closure, source universe and terminal disposition
    # ledger.  Production subsets must therefore be carried inside a complete
    # Stage A artifact (or validated before projection by a future, explicit
    # machine-readable subset-accounting contract); they cannot self-authorize
    # by removing the stage discriminator in a private copy.
    is_full = require_full or bool(data.get("update_specs")) or _compat.looks_like_full_stage_a_artifact(data)
    if not is_full:
        return data, None
    messages = _validate_active_required_docs(data)
    messages.extend(_validate_update_research_recommendation(data))
    if messages:
        return data, _compat._compat_module.fail(messages)
    return _project_full_stage_a_for_v3_compat(data), None


def validate_stage_a_spec(spec, index, messages):
    """Active per-spec validator: V4 + hardening first, then frozen V3 compatibility."""
    validate_stage_a_v4_spec(spec, index, messages, require_contract=True)
    validate_stage_a_v4_hardening(spec, index, messages, require_contract=True)
    return _prior_validate_stage_a_spec(spec, index, messages)


def _v4_gate(data):
    messages = validate_stage_a_v4_payload(data, require_contract=True)
    messages.extend(validate_stage_a_v4_hardening_payload(data, require_contract=True))
    # This is the active A entrypoint: omission of a discriminator must not
    # turn update proposals into unchecked, route-only fragments.
    update_scope = dict(data, stage="A") if "update_specs" in data else data
    messages.extend(_updates.validate_update_specs(update_scope))
    if messages:
        return _compat._compat_module.fail(messages)
    return None


def check_stage_a(data):
    """Active Stage A API. V4 metadata and current authority are mandatory."""
    blocked = _v4_gate(data)
    if blocked is not None:
        return blocked
    compat_payload, blocked = _prepare_v3_compat_payload(data, require_full=False)
    if blocked is not None:
        return blocked
    return _prior_check_stage_a(compat_payload)


def check_stage_a_full(data):
    """Active full-artifact API. V4 authority plus historical shape safeguards are mandatory."""
    blocked = _v4_gate(data)
    if blocked is not None:
        return blocked
    compat_payload, blocked = _prepare_v3_compat_payload(data, require_full=True)
    if blocked is not None:
        return blocked
    return _prior_check_stage_a_full(compat_payload)


def check_stage_a_v3_compat(data):
    """Explicit historical compatibility API; never use as the active Stage A gate."""
    return _prior_check_stage_a(data)


def check_stage_a_full_v3_compat(data):
    """Explicit historical full-artifact compatibility API."""
    return _prior_check_stage_a_full(data)


def check_stage_b(data):
    """Native update lineage keeps evidence obligations without a fictitious strict spec."""
    rows = [row for bucket in ("draft_cards", "draft_blocked", "draft_blocked_schema")
            for row in as_list(data.get(bucket)) if isinstance(row, dict)]
    updates = [row for row in rows if _updates.is_published_update(row)]
    specs = data.get("update_specs", [])
    if not native_update_declared(data):
        return _prior_check_stage_b(data)
    messages = native_accounting_findings(data)
    if not isinstance(specs, list) or any(not isinstance(row, dict) for row in specs):
        messages.append("update_specs must be an array of update specifications")
        specs = []
    new_rows = [row for row in rows if not _updates.is_published_update(row)]
    has_new = bool(new_rows or data.get("strict_passed_spec") or data.get("strict_passed_specs"))
    expected = dict(STAGE_B_EXPECTED_TOP_LEVEL)
    if not has_new:
        expected.pop("strict_gate_metadata_preserved", None)
        expected.pop("execution_anchor_metadata_preserved", None)
    expected["update_spec_binding_preserved"] = True
    for field, value in expected.items():
        if data.get(field) != value:
            messages.append(f"top-level {field} must be {value!r}")
    for row in specs + updates:
        messages.extend(_updates.update_identity_findings(row, str(row.get("update_spec_id", "update"))))
    packages = evidence_packages(data)
    if has_any_source_diversity_field(data):
        validate_stage_b_source_diversity(data, "top-level", messages)
    elif packages:
        for index, package in enumerate(packages):
            validate_stage_b_source_diversity(package, f"evidence_package[{index}]", messages)
    else:
        messages.append("top-level/evidence_packages missing source-diversity lineage fields")
    if messages:
        return _compat._compat_module.fail(messages)
    print("RESULT: PASS_STAGE_B_SCHEMA_CONTRACT")
    return 0


def check_stage_c(data):
    """Review the update identity with the same fact/source stage boundaries."""
    update_rows = [(pool, row) for pool, row in iter_stage_c_items(data) if _updates.is_published_update(row)]
    messages = native_c_alias_findings(data)
    if not update_rows and not messages:
        return _prior_check_stage_c(data)
    if data.get("update_acceptance_guard_applied") is not True:
        messages.append("top-level update_acceptance_guard_applied must be true")
    ordinary = copy.deepcopy(data)
    for pool in STAGE_C_POOLS:
        if pool in ordinary:
            ordinary[pool] = [row for row in as_list(ordinary[pool]) if not _updates.is_published_update(row)]
    if any(list(iter_stage_c_items(ordinary))):
        result = _prior_check_stage_c(ordinary)
        if result:
            messages.append("ordinary new-card Stage C lineage failed")
    for pool, row in update_rows:
        label = f"{pool} {row.get('update_spec_id', 'update')}"
        messages.extend(_updates.update_identity_findings(row, label))
        for field in ("id", "stage_b_lineage", "accepted_pool_lineage_status"):
            if missing_nonempty(row, field):
                messages.append(f"{label}: missing {field}")
        if row.get("id") != row.get("target_card_id"):
            messages.append(f"{label}: id must preserve the published target")
        if "source_story_ids" in row:
            stories = row["source_story_ids"]
            if not isinstance(stories, list) or any(not _nonempty_text(story) for story in stories) or len(stories) != len(set(stories)) or set(stories) != set(row.get("contributor_story_ids") or []):
                messages.append(f"{label}: source_story_ids differ from update contributors")
        for field in STAGE_C_SOURCE_DIVERSITY_REQUIRED:
            if missing_presence(row, field):
                messages.append(f"{label}: missing source-diversity lineage field {field}")
        if pool in STAGE_C_ACCEPTED_POOLS:
            if row.get("update_acceptance_guard_applied") is not True:
                messages.append(f"{label}: update_acceptance_guard_applied must be true")
            if row.get("accepted_pool_lineage_status") != "PASS":
                messages.append(f"{label}: accepted_pool_lineage_status must be PASS")
            if row.get("state") != "accepted_fact_safe" or row.get("stage_c_only") is not True:
                messages.append(f"{label}: accepted_fact_safe state and stage_c_only=true required")
            for flag in STAGE_C_FORBIDDEN_TRUE_FLAGS:
                if row.get(flag) is True or row.get("state") == flag:
                    messages.append(f"{label}: Stage C must not set downstream flag/state {flag}")
    if messages:
        return _compat._compat_module.fail(messages)
    print("RESULT: PASS_STAGE_C_SCHEMA_CONTRACT")
    return 0


def _install_active_cli_gate() -> None:
    """Install the V4 Stage A gate into the historical CLI dispatcher or fail closed."""
    patcher = getattr(_compat, "_patch_module_chain", None)
    compat_module = getattr(_compat, "_compat_module", None)
    if not callable(patcher) or compat_module is None:
        raise RuntimeError(
            "Stage A V4 CLI cannot install the compatibility dispatch hook; refusing V3-only fallback"
        )
    patcher(compat_module, "check_stage_a", check_stage_a)
    patcher(compat_module, "check_stage_b", check_stage_b)
    patcher(compat_module, "check_stage_c", check_stage_c)


if __name__ == "__main__":
    # The CLI is an active governance entrypoint and therefore always uses V4.
    # Private compatibility-hook drift must stop the gate instead of silently
    # falling back to the historical V3-only dispatcher.
    _install_active_cli_gate()
    _compat._compat_module._base_layer._base.sys.exit(
        _compat._compat_module._base_layer._base.main()
    )
