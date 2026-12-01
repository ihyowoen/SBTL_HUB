#!/usr/bin/env python3
"""Shared identity contract for researching and publishing an existing-card update.

An update proposal is not a new-card selection.  Its current research identity,
contributors and exact baseline target travel together without rewriting the
published card's original provenance.  This module validates that identity only;
ordinary evidence, content, independent review and publication gates still run.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys

CONTRACT = "PUBLISHED_CARD_UPDATE_V1"
POLICY_PATH = "docs/CARD_INCREMENTAL_RUN_CONTRACT.md"
OPERATION_TYPE = "update_published_card"
UPDATE_ACTIONS = {"add_source", "correct_fact", "expand_context"}
IDENTITY_FIELDS = (
    "operation_type", "update_spec_id", "target_card_id", "target_source_spec_id",
    "contributor_story_ids", "baseline_card_sha256",
)
OPERATION_FIELDS = (
    "update_spec_id", "contributor_story_ids", "baseline_card_sha256",
    "editorial_handoff_ref",
)
CARD_MIRROR_FIELDS = (
    "id", "source_spec_id", "title", "sub", "gate", "fact", "implication",
    "date", "region", "cat", "sub_cat", "signal", "urls", "related",
    "related_ids", "related_lineage", "fact_sources", "date_role",
    "event_fingerprint", "source_diversity_status", "source_discovery_ledger",
    "single_source_exception", "single_source_reason", "source_origin",
    "source_evidence_entry_count", "source_unique_url_count",
    "source_unique_domain_count", "source_independent_owner_count",
)


def _text(value):
    return isinstance(value, str) and bool(value.strip()) and value == value.strip()


def _unique_strings(value):
    return (isinstance(value, list) and bool(value)
            and all(_text(item) for item in value) and len(value) == len(set(value)))


def _normalise_numbers(value):
    # JSON has one number type.  Do not give 1 and 1.0 different card identities.
    # Non-finite values are not JSON and must never enter a digest.
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("card hash rejects non-finite JSON numbers")
        return int(value) if value.is_integer() else value
    if isinstance(value, dict):
        if any(not isinstance(key, str) for key in value):
            raise ValueError("card hash requires string object keys")
        return {key: _normalise_numbers(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_normalise_numbers(item) for item in value]
    return value


def canonical_card_sha256(card):
    """Hash canonical UTF-8 JSON; the JS gates call this same implementation."""
    if not isinstance(card, dict):
        raise ValueError("card hash requires an object")
    raw = json.dumps(_normalise_numbers(card), ensure_ascii=False, sort_keys=True,
                     separators=(",", ":"), allow_nan=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def json_equal(left, right):
    """JSON equality distinguishes booleans from numbers (unlike Python ==)."""
    return canonical_card_sha256({"value": left}) == canonical_card_sha256({"value": right})


def is_published_update(row):
    """Recognise malformed declarations too, so they cannot fall into another route."""
    return isinstance(row, dict) and (
        row.get("operation_type") == OPERATION_TYPE
        or any(key in row for key in IDENTITY_FIELDS[1:])
    )


def is_update_operation(operation):
    return isinstance(operation, dict) and any(key in operation for key in OPERATION_FIELDS)


def update_identity_findings(row, label="update"):
    errors = []
    if not isinstance(row, dict):
        return [f"{label}: update row must be an object"]
    if row.get("operation_type") != OPERATION_TYPE:
        errors.append(f"{label}: operation_type must be {OPERATION_TYPE}")
    for key in ("update_spec_id", "target_card_id"):
        if not _text(row.get(key)):
            errors.append(f"{label}: {key} must be a nonempty exact identity")
    original = row.get("target_source_spec_id")
    if "target_source_spec_id" not in row or (original is not None and not _text(original)):
        errors.append(f"{label}: target_source_spec_id must explicitly preserve the original string or null")
    if _text(original) and row.get("update_spec_id") == original:
        errors.append(f"{label}: update_spec_id must be distinct from target original source_spec_id")
    if "source_spec_id" in row and row["source_spec_id"] != original:
        errors.append(f"{label}: source_spec_id must preserve target original provenance")
    if not _unique_strings(row.get("contributor_story_ids")):
        errors.append(f"{label}: contributor_story_ids must be a nonempty unique exact ID array")
    digest = row.get("baseline_card_sha256")
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        errors.append(f"{label}: baseline_card_sha256 must be a lowercase SHA-256 digest")
    if "id" in row and row["id"] != row.get("target_card_id"):
        errors.append(f"{label}: id must equal target_card_id")
    after = row.get("card_after")
    if "card_after" in row:
        if not isinstance(after, dict) or after.get("id") != row.get("target_card_id"):
            errors.append(f"{label}: card_after must be the complete target card with its unchanged id")
        else:
            if original is None:
                if "source_spec_id" in after:
                    errors.append(f"{label}: card_after must not invent missing original source_spec_id")
            elif after.get("source_spec_id") != original:
                errors.append(f"{label}: card_after changes original source_spec_id")
            # The canonical baseline can contain historical stage flags such
            # as state=publish_ready. A new B draft must not inherit those as
            # current approval; mirror semantic data, not stage-control flags.
            for key in CARD_MIRROR_FIELDS:
                if key in row and (key not in after or not json_equal(row[key], after[key])):
                    errors.append(f"{label}: card_after and stage row disagree on {key}")
    return errors


def identity_from_operation(operation, baseline_card):
    """Derive rather than trust the target provenance from a locked baseline."""
    return {
        "operation_type": OPERATION_TYPE,
        "update_spec_id": operation.get("update_spec_id"),
        "target_card_id": operation.get("id"),
        "target_source_spec_id": baseline_card.get("source_spec_id"),
        "contributor_story_ids": operation.get("contributor_story_ids"),
        "baseline_card_sha256": operation.get("baseline_card_sha256"),
    }


def identity_matches(left, right):
    """Contributor order does not alter membership; duplicates are checked first."""
    return all(
        set(left.get(key, [])) == set(right.get(key, []))
        if key == "contributor_story_ids" else left.get(key) == right.get(key)
        for key in IDENTITY_FIELDS
    )


def _reinforcement_identities(row):
    result = []
    if _text(row.get("story_id")):
        result.append(row["story_id"])
    for key in ("grouped_story_ids", "source_story_ids"):
        values = row.get(key, [])
        if isinstance(values, list):
            result.extend(value for value in values if _text(value))
    return set(result)


def validate_update_specs(payload):
    """Validate update proposals, and in Stage A their governed source/target scope.

    These proposals authorize research only.  They are not terminal universe
    decisions and are not added to strict_passed_spec or its count.
    """
    if not isinstance(payload, dict):
        return ["update_specs: stage payload must be an object"]
    if "update_specs" not in payload:
        return []
    specs = payload["update_specs"]
    if not isinstance(specs, list):
        return ["update_specs must be an array"]
    errors, seen_specs, seen_targets = [], set(), set()
    strict = payload.get("strict_passed_spec", [])
    strict_ids = {row["spec_id"] for row in strict
                  if isinstance(row, dict) and _text(row.get("spec_id"))} if isinstance(strict, list) else set()
    is_a = str(payload.get("stage", "")).lower() in {"a", "stage_a", "0.1"}
    reinforcement = {}
    if is_a:
        rows = payload.get("existing_reinforcement")
        if not isinstance(rows, list):
            errors.append("Stage A update_specs require existing_reinforcement array")
            rows = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            matches = row.get("baseline_match")
            if not isinstance(matches, list) or any(not _text(x) for x in matches):
                errors.append("Stage A reinforcement baseline_match must be exact card IDs")
                continue
            for identity in _reinforcement_identities(row):
                if identity in reinforcement:
                    errors.append(f"Stage A duplicate reinforcement contributor {identity}")
                reinforcement[identity] = set(matches)
    for index, spec in enumerate(specs):
        label = f"update_specs[{index}]"
        errors.extend(update_identity_findings(spec, label))
        if not isinstance(spec, dict):
            continue
        sid, target = spec.get("update_spec_id"), spec.get("target_card_id")
        if _text(sid):
            if sid in seen_specs or sid in strict_ids:
                errors.append(f"{label}: update_spec_id duplicated or collides with strict selection")
            seen_specs.add(sid)
        if _text(target):
            if target in seen_targets:
                errors.append(f"{label}: duplicate target; aggregate contributors into one update proposal")
            seen_targets.add(target)
        actions = spec.get("update_actions")
        if not _unique_strings(actions) or not set(actions).issubset(UPDATE_ACTIONS):
            errors.append(f"{label}: update_actions must name supported nonempty unique actions")
        if not _text(spec.get("reason")):
            errors.append(f"{label}: concrete update reason required")
        questions = spec.get("evidence_needed_for_stage_b")
        if not (_text(questions) or _unique_strings(questions)):
            errors.append(f"{label}: evidence_needed_for_stage_b must identify research questions")
        if is_a and _unique_strings(spec.get("contributor_story_ids")):
            for identity in spec["contributor_story_ids"]:
                if identity not in reinforcement or target not in reinforcement[identity]:
                    errors.append(f"{label}: contributor {identity} lacks governed reinforcement target {target}")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hash-card", action="store_true")
    args = parser.parse_args()
    if not args.hash_card:
        parser.error("--hash-card required")
    print(canonical_card_sha256(json.load(sys.stdin)))


if __name__ == "__main__":
    main()
