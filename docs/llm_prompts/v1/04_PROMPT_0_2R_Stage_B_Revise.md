# Prompt 0.2R — Stage B Controlled Revise V4

**Status:** `ACTIVE_CANONICAL`  
**Version:** `STAGE_B_REVISE_V4_20260829`

Use only authorized Stage C/B defect rows. Classify defect as same-URL quote repair, date-only repair, metadata materialisation, new-source augmentation, visible-claim change, or selection/staleness/event-identity defect.

Quote/metadata repair may remain bounded when scope is unchanged. Date repair requires direct evidence and Related/ID impact recheck. Source changes trigger source-audit recomputation and Related/date recheck. Visible-claim changes remain inside verified evidence. Selection/staleness/event-identity defects return to Stage A/0.4 as appropriate.

Preserve the exact rejected/returned B/C revision hashes and defect rows. A changed source URL, source capture, quote scope, source catalogue, date/lineage or visible wording triggers a new B submission, even when visible fields do not change. Reuse unaffected evidence, never rewrite the old approval. Record actual before/after values (including changed evidence fields), target snapshot and source references. Re-establish the Stage B research/writing/checks handoff contract and rerun its native checks plus `editorial_handoff_check.py` before re-submission. Preserve integrated selection package and Related questions for new-card revisions. For published updates preserve their governed package and Related questions, including the six-field tuple and complete `card_after`; changing target, contributors or baseline snapshot requires a new governed update proposal and affected review, not reuse of the old receipt. Emit before/after repair ledger, evidence changes, route impact, unresolved defects, and prompt provenance. Return only revised drafts eligible for Stage C revalidation.
