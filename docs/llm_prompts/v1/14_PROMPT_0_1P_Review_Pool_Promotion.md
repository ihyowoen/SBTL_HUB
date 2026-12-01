# Prompt 0.1P — Authorized Review-Pool Promotion V4

**Status:** `ACTIVE_CANONICAL`  
**Version:** `PROMPT_0_1P_V4_20260829`

Use only after explicit authorization to revisit Stage A `candidate_review_pool` items. Perform bounded research needed to resolve the recorded promotion question. Reapply integrated Stage A four judgments, anchor classes, decision-value score/caps, before/after chain, baseline/Related pre-pass, and Stage B source-path viability against current baseline.

## Preserve parent and authorization scope

Freeze the parent Stage A artifact hash, locked run/baseline binding, exact authorized review-pool story identities, and the specific bounded research question before promotion. Reconcile the successor against the parent: identical original/discovered candidate identity set, no missing/duplicate rows, every changed disposition/spec association inside authorized scope, and all previously valid unchanged strict specs preserved. If an existing strict spec or its evidence actually changes, invalidate only dependent approvals and use the earliest responsible repair route. Record parent and successor hashes, allowed IDs, actual changed IDs, before/after outcomes and unchanged IDs; do not regenerate completed decisions merely to assemble a successor.

An ordinary 0.1P promotion is restricted to the authorized review pool. Historical re-emission/recovery of already-authorized selections or a correction involving a prior watch/support/reject outcome is a bounded Stage A recovery/remediation, not evidence that ordinary 0.1P may bypass its entry restriction. Preserve its separate authorization and exact identity audit. Same-event reinforcement/correction of a published card stays outside strict new-card promotion.

## Machine-bound promotion contract

A promoted review-pool item is not a separate Stage A bypass artifact. A successful promotion must be re-emitted through the ordinary validator-bound Stage A passing bucket:

`strict_passed_spec[]`

Each promoted item must contain the complete current Stage A V4 schema and must satisfy the same policy version, selection route, score/cap metadata, Related pre-pass, date-role, evidence-path, and V3-compatibility requirements as an item that passed Stage A on its first review.

The surrounding artifact must be Stage-A-compatible and include the ordinary Stage A top-level PASS gates required before Stage B. Promotion provenance may be recorded separately, but `promoted_strict_passed_spec` must not be used as the only passing bucket and must never be treated as authorization to skip the Stage A machine gate.

Non-promoted items remain in review/watch/support/reject with an evidence-backed reason. Only items present in validated `strict_passed_spec[]` may enter the Stage B new-card queue. Published-card reinforcement uses the independently governed `update_specs[]` research route under `CARD_INCREMENTAL_RUN_CONTRACT.md` §6.4, not strict promotion. Do not bypass duplicate, cardability, freshness, Related, or news-value gates.

Before Stage B, run both active Stage A checks:

`python validation_scripts/stage_artifact_contract_check.py A <PROMOTED_STAGE_A_JSON> --formal-run-binding <LOCKED_RUN_BINDING_JSON>`

`python validation_scripts/stage_lineage_contract_check.py stage_a <PROMOTED_STAGE_A_JSON>`
