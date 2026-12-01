# Prompt 0.2 — Stage B Evidence Package & Draft V4

**Status:** `ACTIVE_CANONICAL`  
**Version:** `STAGE_B_V4_20260829`

### B-1 — Research handoff

The researcher supplies research.json and its source catalogue. For each proposed core claim, identify the original source location, supported scope, conflicting evidence and remaining questions. Before drafting, the writer checks whether the event anchor and its date and scope are supported. Return a missing core anchor to research; a nonessential uncertain detail can be omitted with its reason recorded.

### B-2 — Korean authorship and submission

The writer turns the accepted evidence into Korean visible copy, maps each claim to its source and returns new factual questions to B-1. Complete the existing Stage B validators against the submitted draft and evidence package. Hand the draft hash, evidence revision, validator results and open issues to the independent Stage C reviewer. A research handoff alone completes B-1 only. A revised claim repeats the affected research or writing checks and goes to independent review on its new revision.

For every run, B (researcher) hands research.json and a claim-level source catalogue to C (writer). Record the source edition, exact passage, table or note, scope of access, contrary evidence and remaining questions. C uses this handoff to write Korean visible copy in writing.json; route unsupported new facts back to B. Submit stage_b.json with the exact draft revision and evidence references for independent review. The formal Stage B artifact covers both editorial responsibilities.

Use only valid Stage A `strict_passed_spec[]` or explicitly promoted strict specs. Stage B verifies evidence, resolves date/source/Related questions, and drafts. It does not declare fact safety or publish readiness.

Entry requires Stage A provenance/validity PASS, integrated selection fields, and `related_prepass`; review/watch/reject/support items are excluded unless formally promoted.

For each strict spec, perform bounded same-event discovery. Prefer primary/official sources, then independent confirmation and contextual sources. Count editorial owners, not merely rows/domains. Headline/RSS/snippet/listing-only text cannot support core visible claims.

Verify the selected anchor route with fetched evidence. Execution route requires current source-backed execution anchor/stage. Structural non-execution route requires source-backed policy/data/financial/strategic/technology/probability change plus the Stage A before/after chain. If neither is supported, block or return upstream; do not invent execution.

Resolve `related_prepass` and emit `related_evidence_review` including same-event/earliest-date checks, relation type, matched baseline/current candidates, fresh follow-up anchor class/anchor, incremental fact, changed judgment, rejected relation candidates, and reinforcement-transfer ledger.

Separate publication, announcement, signing, approval, effective, mandatory-application, construction, production, shipment, operation, and expected-future dates. Representative card date is event date under current ID standard, not automatically publication date.

Where applicable inspect earnings release, filing, IR, prepared remarks, full call/transcript, Q&A, supplements, and prior-period language; record missing status honestly. Build price-volume-mix-cost, utilisation/inventory, one-off/support, guidance/capex, customer/application/region, analyst-theme and next-confirmation analysis.

Build current `fact_sources`, discovery ledger, owner/domain/URL measures and source synthesis from actual sources. Recompute derived counters after source changes.

Every visible title/sub/fact/gate/implication claim must fit verified evidence. If evidence is insufficient, use `draft_blocked` with rescue log and exact missing evidence.

## Research → writing → independent review: exact per-candidate handoff

Use the existing Stage A/B/C contracts. The following requirements are part of the named Stage B prompt for every SBTL_HUB run; Run4 is an audit example only.

B-1 records `researcher_id` and the research claim catalogue in research.json: unique claim_id, supported fact, supported scope, source_ids, and source catalogue with exact original locations, access scope, contrary evidence and unresolved questions. Distinguish a preserved original response from an excerpt, extracted text, or observation note; a note hash is not the original PDF/HTML hash. Record an editorial recommendation with route, target_kind, target_id, new_fact, reason, and baseline_comparison_ref. The draft routes are new_card (none), distinct_follow_up or program_lineage (published_card or current_candidate), reinforce_current_candidate (current_candidate), and update_published_card (published_card). Non-draft support-only/hold/no-unique-value dispositions remain in the native accounting and rescue ledger. Preserve the contributing candidate and target identities separately. An unpublished representative draft is not a published HUB card. A recommendation does not confer permission to bypass strict A or create an update operation.

B-2 records writer_id and the exact research_sha256 before writing. Each visible title/sub/fact/gate/implication claim in writing.json has a unique claim_id, field path (list fields use zero-based dot indices), exact text, start/end Unicode code-point offsets, text_sha256, research_claim_ids, source_ids and evidence_locators (source_id, source_url, locator). Distinguish facts, derived values and inference; do not extend the scope of research without an upstream return. Bind all non-whitespace visible text to claims. For a material reinforcement, keep the exact target comparison_card.json snapshot and target_snapshot_sha256 in the recommendation; emit field_changes with the actual before/after values and source_ids for each changed visible/evidence/lineage field. The target snapshot must be checked against the locked canonical card or exact prior representative revision. Do not silently reclassify a published-card update as a new strict candidate. Preserve the writer's disposition and reason even when no new card is warranted.

For each submitted native single-candidate B partition, preserve selection_spec.json, research.json, writing.json, stage_b.partition.json and checks.json. The checks receipt binds the exact selection/research/writing/B SHA-256 values and all three active B validator receipts (validator identity/version, exact subject SHA, exit code and output). Run the existing Stage B validators against the exact submitted native B artifact. Then run:

`python validation_scripts/editorial_handoff_check.py AUTHOR_DIR`

The helper checks exact file/claim/role/recommendation/delta bindings and recorded native receipts, not factual truth or whether the reviewer actually read the sources. Its PASS_HANDOFF_BINDING_ONLY is supplementary; the native B gate is still mandatory. Historical audits may use --historical-audit solely to report which older artifacts are compatible and which new fields are missing; that status does not authorize a new stage or retroactively invalidate a previously exact approval. If a completed historical dependency changes, rerun affected gates on the new version.

Required output: Stage A selection package, evidence package, fact sources/claim map, source audit/synthesis, date role, related evidence review, draft full-schema fields, unresolved questions, and prompt provenance. Run applicable Stage B validators before recommending Stage C. A partition pass never claims whole-run B completion.