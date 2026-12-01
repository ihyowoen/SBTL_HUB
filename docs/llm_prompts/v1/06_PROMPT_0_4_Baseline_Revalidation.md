# Prompt 0.4 — Current-Baseline Addability Revalidation V4

**Status:** `ACTIVE_CANONICAL`  
**Version:** `PROMPT_0_4_ADDABILITY_V4_20260829`

## Purpose
Determine whether each latest `accepted_fact_safe` new card is still addable, or each native published-card update is still applicable, against the exact current canonical full and current accepted batch.

**This is not the first Related audit.** Stage A pre-passed lineage, Stage B resolved evidence, and Stage C locked it. 0.4 revalidates identity/lineage after baseline movement and current-batch interaction.

Use only latest accepted versions. Reconcile each candidate with its exact current research/writing/B/C tuple and actual accepted C disposition. An older accepted draft with a replacement pending is history, not the approval of that replacement. An unpublished current-run representative is not an existing published card. For same-event source transfers, track the contributing candidate separately and do not double-count it as an insert. For a published-card reinforcement/update, preserve the exact six-field update tuple, complete `card_after` and reviewed field delta under `CARD_INCREMENTAL_RUN_CONTRACT.md` §6.4. Confirm that the entire target still equals the locked baseline snapshot and that C approved this exact proposal. Emit a valid native update in the shared passing bucket with `update_merge_safe`; retain the separate route identity rather than labeling it a new card. Re-lock current main/full SHA. If baseline moved, use the new baseline and record it.

Checks: exact/canonical URL, normalized title and source-story collision, event fingerprint/broader representative coverage, Stage C locked relation and predecessor/successor judgment, fresh anchor, candidate-to-candidate edges, stale republication, target existence, update/reinforcement opportunity, and card-ID/date implications.

## Machine-bound output contract

The artifact envelope must declare:

- `stage: "0.4"`
- `run_id` equal to the independently locked formal run envelope
- a passing `status`
- `base_main_commit_sha` equal to the exact current run `base_main_commit_sha`
- `base_full_blob_sha` equal to the exact current run `base_full_blob_sha`

A prior 0.4 artifact from an older canonical baseline is invalid even when its candidate identity and prior result are otherwise unchanged. Re-run baseline addability after any canonical baseline movement.

The single passing production bucket is **`addable_merge_safe[]`**. Do not emit passing cards only under route-specific top-level bucket names.

Every item in `addable_merge_safe[]` must contain at least:

- `source_spec_id` for a new card, or the complete native six-field update tuple and `card_after` for a published update
- `event_fingerprint`
- `related_lineage`
- `addability_outcome`

`addability_outcome` preserves the semantic route and must be exactly one of:

- `addable_merge_safe_new_unrelated`
- `addable_merge_safe_distinct_follow_up`
- `addable_merge_safe_program_lineage`
- `update_merge_safe` (native published-card update only)

A native update must revalidate the same event/target, justified correction or reinforcement, date implications and unchanged existing Related graph. A new event discovered during review returns to selection; a no-op returns to already-reflected/support accounting. Non-passing items remain outside `addable_merge_safe[]` and may use these explicit dispositions: `duplicate_hold_same_event`, `existing_reinforcement`, `existing_card_update`, `baseline_conflict`, `review_pool_deferred_related_uncertain`.

The artifact must also emit `lineage_guard: "PASS"` only when every item in the passing bucket has survived the current-baseline identity, Related, and addability checks. An empty passing bucket is not a successful 0.4 result when accepted Stage C candidates were supplied; account for every supplied candidate in either the passing bucket or a non-passing disposition.

Reset downstream publish-readiness flags. Addable means safe to continue through post-acceptance QC, not ready to merge. Carry the Stage C selection/anchor/lineage package unless explicitly routed upstream. Emit complete accounting and baseline provenance.

Before 0.5, the artifact must pass:

`python validation_scripts/stage_artifact_contract_check.py 0.4 <PROMPT_0_4_JSON> --formal-run-binding <LOCKED_RUN_BINDING_JSON>`

This catches missing run_id/baseline drift at this stage. Preserve partition scope, passed IDs and every held/deferred ID; do not call a partition result the entire run's 0.4 exit.
