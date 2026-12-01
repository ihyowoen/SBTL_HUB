# Prompt 0.7C — Independent Completeness & News-Value Review V4

**Status:** `ACTIVE_CANONICAL`  
**Version:** `PROMPT_0_7C_V4_20260901`

Run separately from authoring/final QC.

Six rounds: (1) universe accounting; (2) existing-full duplicate/reinforcement/update/follow-up/new-event challenge; (3) event-stage/lineage challenge; (4) fact/claim completeness; (5) news-value/scoring/caps/urgency challenge; (6) exclusion/rescue red-team.

For native published updates, round 5 challenges the correction/contribution value and whether an actual separate event was hidden as an update; it does not invent a new-card novelty score. Full facts, evidence, target and independent review obligations remain in scope. Recheck mandatory regions/topics and zero-coverage structural lenses. Do not force cards for balance.

## Six-round execution receipt

Contract: `SIX_ROUND_OPERATION_BINDING_V1`.

For every native published-card update, and for all new runs whose locked canonical policy contains this contract, a summary PASS, self-reported booleans or the operations hash alone is insufficient. Complete all six rounds independently of research/drafting/authoring. Record the actual distinct `reviewer_id` and non-empty `authoring_actor_ids[]` (not overlapping the reviewer). Never invent an identity or claim independence when a separate reviewer is unavailable.

The machine-bound `six_round_review[]` must contain exactly six rows in this order:

| round | name |
|---|---|
| 1 | `universe_accounting` |
| 2 | `baseline_duplicate_reinforcement_followup` |
| 3 | `event_stage_lineage` |
| 4 | `fact_claim_completeness` |
| 5 | `news_value_scoring_caps_urgency` |
| 6 | `exclusion_rescue_red_team` |

Each row contains `round`, `name`, `status: "PASS"` only after that round actually passes, a concrete non-empty `finding`, the exact `reviewed_operations_sha256`, non-empty unique `checked_artifact_refs[]` pointing to the repository JSON evidence actually examined, and `checked_artifact_sha256` (an object mapping exactly those refs to SHA-256 of their reviewed raw bytes). A changed file invalidates the corresponding receipt even if its path and the operation SHA are unchanged. Do not reference/hash the 0.7C receipt itself. In round 2 compare each existing-card candidate to the exact canonical target; distinguish an unpublished representative's revision, an already-published correction/reinforcement and a genuinely new follow-up. Record the actual before/after claim and source delta; do not force a published update into the new-card strict bucket.

Round 2 also emits `reinforcement_dispositions[]`, exactly one row for each story identity (including grouped source story identities) in the checker-validated Stage A `existing_reinforcement[]` pool. An empty pool requires an empty array. The current-run selection artifact remains the authority: no omission, duplicate, or invented candidate is allowed. Each row includes `candidate_identity` and non-empty `target_decisions[]`:

- `target_kind: "published_card"`: use an exact ID in the locked canonical full; individually account for every Stage A `baseline_match[]` ID. Allowed dispositions: `already_reflected`, `support_only`, `comparison_only`, `deferred`, `published_update`. A native `published_update` decision additionally records the exact `update_spec_id`; only contributors present in that governed proposal may claim this action.
- `target_kind: "current_run_spec"`: use an exact governed strict spec ID, not a production card ID. Allowed dispositions: `current_run_reinforcement`, `support_only`, `comparison_only`, `deferred`. An actual current-run reinforcement requires the representative's insert operation.
- `target_kind: "unresolved_target"`: `target_id: null`, `disposition: "deferred"` only. Do not invent a published or current-run target.
- For every decision record `target_id`, `disposition`, concrete `reason`, and non-empty unique `checked_artifact_refs[]`; deferred decisions also require `reopen_if`. Record evidence-backed reasons for already-reflected, comparison-only and support-only outcomes, not generic dismissals. An unresolved material exclusion remains a blocker, not a permissible deferred shortcut.

All target-decision checked artifact references must also be listed and byte-hash-bound in round 2. The exact set of declared `operations.update[]` target IDs must equal the reviewed `published_update` target set. For native updates, the reviewed contributor identities for each target/update_spec_id must equal both the operation contributor set and governed Stage A update proposal; account separately for comparison targets and other dispositions. The union of the six round reference/hash maps must cover every operation stage artifact and `editorial_handoff_ref`, the author `selection_spec.json`, `research.json`, `writing.json`, `stage_b.partition.json`, `checks.json`, `comparison_card.json`, and the review `stage_c.partition.json`, `decision.json`, `native_receipt.json`. Include the actual handoff researcher/writer/author execution identities in `authoring_actor_ids`, keeping this reviewer separate. Review those exact bytes and preserve the exact operation hash; same-path replacements cannot inherit approval. This mechanical reconciliation complements the native A→0.7 update approval chain under `CARD_INCREMENTAL_RUN_CONTRACT.md` §6.4. An accounted candidate, historical direct-add replay or reviewed delta alone is not formal update authorization.

Include `six_round_contract: "SIX_ROUND_OPERATION_BINDING_V1"` and `operation_freeze` containing `status: "PASS"`, the exact insert/update/related_add counts, expected_before, expected_after and reviewed_operations_sha256. The count and hash must match the final card-run. The locked-policy gate in `scripts/validate_card_run_stage_artifacts.mjs` blocks missing, duplicated, failed or stale rounds, missing artifact references, conflicting recorded reviewer identity and mismatched counts. It complements (does not replace) semantic QC, terminal identity accounting and independent source review. A mechanically valid receipt does not establish that the recorded human/model review truly occurred.

Do not retroactively fabricate these fields for historical runs under earlier locked policy. Any incomplete round blocks a new authorization.

## Formal card-run binding

Before authorizing Prompt 0.8, prepare the exact proposed current-run operation set (`insert`, `update`, `related_add`) **without mutating canonical data** and calculate its stable SHA-256 using the same canonical operation serialization as the card-run engine. The independent reviewer must review that exact operation set, not a later silently changed set.

The formal 0.7C artifact used as `independent_completeness_ref` must contain the machine-required envelope and exact run bindings. Because this workflow explicitly does **not** claim absolute global completeness, the canonical passing state is `PASS_WITH_DECLARED_RESIDUAL_RISK` and `residual_risks[]` must contain at least one concrete residual-risk statement. An empty `residual_risks[]` is inconsistent with that status and is merge-blocking.

```json
{
  "stage": "0.7C",
  "status": "PASS_WITH_DECLARED_RESIDUAL_RISK",
  "completeness_status": "PASS_WITH_DECLARED_RESIDUAL_RISK",
  "run_id": "<exact card-run run_id>",
  "base_main_commit_sha": "<exact locked main SHA>",
  "base_full_blob_sha": "<exact locked data/cards.full.json blob SHA>",
  "document_universe_manifest_ref": "<exact 0.0D artifact ref>",
  "coverage_discovery_ref": "<exact 0.0C artifact ref>",
  "reviewed_operations_sha256": "<stable SHA-256 of the exact proposed operations object>",
  "source_universe_accounted": true,
  "regional_search_complete": true,
  "topic_search_complete": true,
  "baseline_follow_up_review_complete": true,
  "review_pool_rescue_complete": true,
  "must_report_candidates_accounted": true,
  "material_exclusions": [],
  "known_unknowns": [],
  "residual_risks": [
    "Absolute global completeness beyond the registry-bound search universe is not claimed."
  ],
  "reviewer_independence": "SEPARATE_PASS",
  "prompt_0_8_authorized": true
}
```

`status` is the machine stage status. `completeness_status` is the editorial completeness conclusion and must exactly equal `status`. `PASS_WITH_DECLARED_RESIDUAL_RISK` is valid only when `residual_risks[]` is non-empty and each entry is a concrete non-empty residual-risk statement.

The following bindings must exactly equal the subsequent formal card-run fields:

- `run_id`;
- `base_main_commit_sha`;
- `base_full_blob_sha`;
- `document_universe_manifest_ref`;
- `coverage_discovery_ref`;
- `reviewed_operations_sha256`.

If Prompt 0.8 changes any proposed operation after this review, the operation SHA changes and the prior 0.7C authorization becomes stale. Re-run the affected completeness review and emit a newly bound 0.7C artifact before merge preparation may continue.

Absolute global completeness is not claimed. Any unaccounted must-report candidate, mandatory coverage gap, unresolved material exclusion, missing independent pass, empty/false residual-risk declaration, binding mismatch, or operation-set drift blocks 0.8.
