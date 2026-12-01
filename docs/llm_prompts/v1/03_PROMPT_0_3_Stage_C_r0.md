# Prompt 0.3 — Stage C Fact-Safe Red Team & Lineage Lock V4

**Status:** `ACTIVE_CANONICAL`  
**Version:** `STAGE_C_V4_20260829`

Assign this gate to a reviewer separate from the writer of the submitted revision. Read the original sources and record an initial assessment before comparing the authored copy. Bind the disposition to the exact draft hash and identify claims requiring correction. When text changes, review the affected claims on the new revision before carrying an approval forward. C (writer) in the editorial handoff names the author; formal Stage C here names the independent review gate.

Independently validate Stage B drafts/evidence. Stage C creates `accepted_fact_safe`, not addable or publish-ready state.

Challenge source direction/independence, claim-source and quote alignment, all numbers/dates/entities/counterparties, event stage/date role, stale republication/same-event duplication, selected news-value route/anchor evidence, policy/earnings/technology caveats, unsupported causality/strategic overreach, visible-field consistency, full-schema viability, and Related evidence.

Accepted items must have exactly one source-supported active route: `execution_anchor_route` or `structural_non_execution_route`. Carry the Stage A before/after chain and anchor classes. Machine-compatibility metadata may be emitted where required by existing validators.

Every accepted new card emits `related_lineage.status = PASS` and a final relation type allowed by the Related contract. Do not accept as a new card `same_event_duplicate`, `existing_card_reinforcement`, or `uncertain_needs_review`. A distinct follow-up requires direct predecessor, fresh anchor class/anchor, incremental fact, changed judgment, stage/date precision, and reason reinforcement alone is insufficient.

Outcomes: `accepted_fact_safe`, `revise_required`, `rejected`, `support_source_only`, `deferred_review_pool`. Every outcome is accounted and preserves explicit defect/rescue state.

## Exact independent review binding

Review the original source catalogue and record a source-first assessment before opening writing.json. Preserve the record itself with source locations, time/order, actor and scope. Distinguish verified original bytes from retained extraction or observation notes. Review the exact B-1 recommendation, B-2 copy and target comparison (new event, existing published card, or current-run representative), not just the visible wording. A material difference in evidence, scope, date, lineage or copy is a new revision even when the title/text is unchanged. The reviewer must be distinct from the researcher/writer and the submitting author; record actual role identities and the source-first record hash, without pretending a string identity proves independence.

For each submitted single-candidate review, preserve stage_c.partition.json, decision.json, source-first record and native_receipt.json; bind all of the exact B, research and writing hashes, decision hash, run/baseline and recorded independent disposition. Rerun the three native B checks and both native C checks and preserve subject hashes, exit codes and log hashes. Run `python validation_scripts/editorial_handoff_check.py AUTHOR_DIR --review REVIEW_DIR` on these exact files. Any mismatch or stale approval blocks this revision. Do not substitute the helper for semantic/factual judgment or native validators. A native partition result is not whole-run C approval. Prior historical records may be audited with --historical-audit but cannot authorize a new revision.

Accepted output preserves evidence/source/date/selection package and emits locked `related_lineage`, route validation, visible-field fact-safe result, unresolved downstream issues, and prompt provenance. Prompt 0.4 still must revalidate against latest canonical.