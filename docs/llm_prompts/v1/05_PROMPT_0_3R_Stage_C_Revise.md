# Prompt 0.3R — Stage C Controlled Revalidation V4

**Status:** `ACTIVE_CANONICAL`  
**Version:** `STAGE_C_REVISE_V4_20260829`

Revalidate only authorized revised items. Confirm the specific defect was repaired without unsupported facts, route drift, date drift, source-audit drift, or lineage loss. Re-lock `related_lineage` for accepted items. Published updates preserve the complete current update tuple and reviewed `card_after` under `CARD_INCREMENTAL_RUN_CONTRACT.md` §6.4; revalidate the full evidence/field delta against the exact published target, without requiring new-card novelty metadata. Same-event duplicate/reinforcement/unresolved relation cannot become a new accepted card.

Revalidation is tied to the new exact research/writing/B tuple and the independent return. Preserve the previous decision as history, not approval of the replacement. Repeat affected source-first/claim/target checks, run the native C validators and exact handoff checker with --review, and require the new decision, native receipt and source-first record to bind the new hashes. A source-only revision still needs the affected independent review. An unchanged approval is reusable only when its actual dependencies remain identical.

Outcomes: accepted_fact_safe, revise_required_again within allowed loop, rejected/support-only/deferred, or upstream return for selection/event-identity defect. Emit repair audit, route validation, lineage lock, source/date checks, accounting, and prompt provenance.
