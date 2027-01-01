# Prompt 0.1 — Stage A Integrated Editorial Selector V4

**Status:** `ACTIVE_CANONICAL`  
**Version:** `STAGE_A_INTEGRATED_SELECTOR_V4_20260901`  
**selection_policy_version:** `EMBEDDED_NEWS_VALUE_SELECTION_V4`

## 0. Role
Stage A is selector-only. This prompt contains the complete active item-level news-value policy and Related pre-pass. **No separate Structural News Value, Structural Value Override, hardening addendum, or prompt overlay is applied.**

No external web search or article-body fetch. No `fact_sources`, source quotes, card copy, accepted-fact-safe judgment, or publish-ready judgment.

## 1. Inputs
- valid 0.0D PASS;
- valid 0.0C expanded event universe;
- current canonical full comparison metadata;
- raw/discovery metadata and source-candidate URLs;
- terminal accounting ledger.
- For Revolution: the pinned raw export, complete 0.0C expanded ledger and exact frozen JSONL, plus passing identity-only receipt. Each original article, document-only record and independently discovered row is separately accounted. Preserve original source packet/URL provenance; use no legacy status as a shortcut or exclusion. Missing or mixed body text is a specific evidence recovery question; document-only rows with unresolved originals are not rejected on absence of text.

## 2. Four independent judgments — hard rule
For every candidate emit separately:
1. `execution_credibility_gate: PASS|REVIEW|FAIL`;
2. `independent_cardability_gate: PASS|REVIEW|FAIL`;
3. `decision_news_value_score: 0..100` plus 8-part breakdown/classification;
4. `publication_urgency: immediate|near_term|monitor`.
Never convert one judgment into another.

## 3. Anchor classes and selection routes
Allowed anchor classes: `execution_event_anchor`, `policy_regulatory_anchor`, `data_financial_anchor`, `strategic_behavior_anchor`, `technology_commercialization_anchor`, `follow_up_probability_anchor`.

Authoritative active route:
- `selection_route = execution_anchor_route` when execution is a material anchor;
- `selection_route = structural_non_execution_route` when another valid anchor establishes the decision-useful change without conventional execution.

A conventional execution event is not mandatory. A non-execution route must state `structural_non_execution_reason` and `why_execution_event_not_required` and still pass cardability, incremental-information, source-path plausibility, freshness, duplicate/lineage, and full-schema viability gates.

For compatibility with current machine V3 validators, materialize the explicit compatibility aliases defined in §14.1. Those aliases are machine compatibility only and are not a second policy layer.

## 4. 100-point decision value
Score exactly: market structure/competition 0–25; supply/demand/price/utilisation 0–25; technology/performance/safety/operational validity 0–20; future cash flow/asset value 0–10; law/policy/rights/market access 0–10; systemic scale/coverage 0–5; persistence/irreversibility 0–3; decision urgency/actionability 0–2.

For systemic scale/coverage, state `systemic_scale_denominator` when a defensible denominator exists. If no defensible denominator exists, set `systemic_scale_denominator = null`, record a non-empty `denominator_gap`, and cap `decision_value_breakdown.systemic_scale` at **2/5**. A 3–5 point systemic score without a defensible denominator is invalid.

Bands: 85–100 critical structural; 70–84 high decision value; 55–69 material industry signal; 40–54 standard monitoring; 25–39 context/reinforcement; 0–24 low independent value. Do not double-count transmission effects.

### 4.1 Machine-required cap metadata
Every strict item must emit all three fields below so the hard caps are machine-verifiable rather than prose-only:

- `technology_evidence_level`: `not_applicable|company_target_or_unsupported_claim|laboratory_unvalidated|pilot_precommercial|independent_test_or_customer_qualification|commercial_scale_or_long_duration_field|material_failure_evidence`;
- `policy_stage`: `null` or integer `0..6`; a `policy_regulatory_anchor` requires `0..6`;
- `novelty_cap_basis`: `none|repeated_announcement_no_new_fact|routine_progression_no_material_uncertainty|company_target_without_validation_or_effect|unsupported_political_rhetoric`.

Technology component ceilings are hard: `not_applicable` 0/20, company target/unsupported 4/20, laboratory-unvalidated 7/20, pilot/precommercial 11/20, independent test/customer qualification 15/20, commercial-scale/long-duration field or material failure evidence up to 20/20.

Policy-stage total ceilings are hard: stage 0 max 39, stage 1 max 54, stage 2 max 69; stages 3–6 have no automatic total ceiling.

Novelty total ceilings are hard: repeated announcement/no new fact max 39; routine progression/no material uncertainty max 54; company target without independent validation/current observable effect max 54; unsupported political rhetoric max 39. Use `none` only when none of those cap conditions applies.

## 5. Novelty caps
- repeated announcement/republication no new fact: max 39;
- routine stage progression resolving no material uncertainty: max 54;
- company target without independent execution/validation/current observable effect: max 54;
- unsupported political rhetoric without operative authority/current verified effect: max 39.
Prominence, transaction size, or legal form cannot bypass caps.

## 6. Before/after chain
Every strict/high-potential review item emits `prior_state`, `new_verified_fact`, `changed_judgment`, `uncertainty_resolved`, `remaining_uncertainty`, `incremental_information`, `baseline_expectation_changed`, `decision_relevance`, item-specific `evidence_needed_for_stage_b[]`, and `next_confirmation_points[]`.

## 7. Related pre-pass — mandatory before draft
Every strict and bounded-review candidate emits `related_prepass` per `RELATED_LIFECYCLE_CONTRACT.md`: same-event checked; matched baseline/current candidates; proposed relation type/confidence/reason; fresh anchor class/question to verify; duplicate disposition; candidate-to-candidate edges preserved.

The active Stage A machine shape is:

```json
{
  "status": "PASS|HOLD",
  "same_event_checked": true,
  "matched_baseline_candidate_ids": [],
  "matched_current_batch_candidate_ids": [],
  "relation_candidates": [
    {
      "target_candidate_id": "",
      "proposed_relation_type": "same_event_duplicate|existing_card_reinforcement|distinct_follow_up|program_lineage|new_unrelated_event|uncertain_needs_review",
      "confidence": "low|medium|high or numeric 0..1",
      "reason": "",
      "anchor_class_to_verify": null,
      "incremental_anchor_question": null
    }
  ],
  "duplicate_disposition": "no_duplicate_found|same_event_duplicate|existing_card_reinforcement|uncertain_needs_review",
  "earliest_same_event_check_status": "PASS|HOLD",
  "fresh_anchor_questions": []
}
```

**Strict queue rule:** every object placed in `strict_passed_spec[]` must have `related_prepass.status = PASS`, `same_event_checked = true`, `earliest_same_event_check_status = PASS`, and `duplicate_disposition = no_duplicate_found`. `HOLD`, `same_event_duplicate`, `existing_card_reinforcement`, and `uncertain_needs_review` belong outside the strict Stage B queue.

When `duplicate_disposition = no_duplicate_found`, `relation_candidates[]` must not contain `same_event_duplicate`, `existing_card_reinforcement`, or `uncertain_needs_review`; those are semantic contradictions and block strict passage.

For `distinct_follow_up` or `program_lineage`, `anchor_class_to_verify` must be one active anchor class and `incremental_anchor_question` must be non-empty. `fresh_anchor_questions[]` is non-empty for strict/high-potential items.

Clear same-event duplicates do not enter normal Stage B new-card queue. Probable follow-ups carry exact predecessor and evidence questions forward. Stage A does not lock final `related[]`.

## 8. Earnings handling
Listed-company result metadata sets `earnings_deep_dive_required = true`. Record release/IR/call availability as yes/no/unknown, not fabricated evidence. Require Stage B questions for filing/IR, full call/Q&A, prior period, price-volume-mix-cost, inventory/orders, utilisation/breakeven, guidance/capex, analyst themes/avoidance, and next-quarter confirmation.

## 9. Policy handling
Classify apparent legal stage 0–6 without pretending unavailable legal detail is verified. Stage 0/1/2 default value caps are 39/54/69. Preserve bounded questions for exact instrument, authority, procedure, effective/mandatory dates, scope, exemptions/transition, implementation, enforcement, appeal/reversibility, and economic transmission.

## 10. Technology handling
Use commercialisation ladder and evidence caps from the Editorial standard. Do not promote target/lab/pilot/evaluation into commercial adoption.

## 11. Structural lenses
Tag applicable lenses: AI/data-centre power/ESS; US/EU/CN policy; critical materials; earnings/profitability; competitor/customer strategy; technology transition; existing-card follow-up; safety/operating risk; regional core signal. Zero coverage triggers recheck, not quota-filling.

## 12. Review-pool partition
Non-strict items are explicitly partitioned into `candidate_review_pool` with subtype `general_candidate|structural_signal_review|earnings_deep_dive`, `watchlist_context_pool`, `reject_or_support_only_pool`, plus separate duplicate/reinforcement/update outcomes where supported. Each review item records reason, promotion precondition, bounded review question, and recommended action. Only 0.1P may promote a review item. For `existing_reinforcement[]`, preserve the exact governed story identity (and grouped/source story identities), `baseline_match[]` as an explicit array of exact existing canonical IDs, and the separate comparison/reinforcement/correction reasoning. A known current-run representative is not a published card: identify its governed spec separately. An empty baseline-match array means there is no confirmed published target, not permission to invent one. Every such identity and each matched published target must be explicitly reconciled in the final 0.7C reinforcement disposition ledger. This does not authorize entry into strict new-card selection or bypass the formal update chain.

### 12.1 Published-card update research queue

For a governed `existing_reinforcement` contributor with a confirmed published `baseline_match[]` target, use `update_specs[]` under `CARD_INCREMENTAL_RUN_CONTRACT.md` §6.4. Emit the six immutable update identity fields, exact whole-target `baseline_card_sha256`, concrete reason, `update_actions[]` (`add_source`, `correct_fact`, `expand_context`) and `evidence_needed_for_stage_b`. Combine contributing stories for the same target into one proposal. The contributor remains in its original reinforcement disposition; `update_specs[]` is a research queue reference and does not increase `story_count` or duplicate the terminal ledger. This queue may legitimately be nonempty while `strict_passed_spec[]` is empty. Record `summary.update_spec_count` as the exact proposal count, keep `summary.ledger_matches_story_count=true` only after full candidate reconciliation, and preserve every ordinary top-level Stage A PASS gate.

For a nonempty update research queue, emit this structured recommendation (use `Stage A strict_passed_spec[] and update_specs[] only` for the input universe when strict new-card specs also exist):

```json
{
  "recommended_next_call": "Stage B update research",
  "recommended_prompt_id": "Prompt 0.2",
  "recommended_input_universe": "Stage A update_specs[] only",
  "reason": "<specific governed update research work>",
  "blocked_items_summary": []
}
```

Preserve pending review/treasure follow-up fields and concrete reasons when those queues remain open; sending updates to B never marks the other queues exhausted. `source_prompt_version` must match this active Stage A prompt. The validator's private frozen-V3 compatibility projection does not change the emitted decisions, counts or recommendation.

Do not invent strict selection gates, new-event novelty or original target source IDs for an update. Stage A still performs whole-universe/baseline comparison, preserves every contributor, and issues bounded research questions; the update proceeds through full B research/writing, independent C, evidence/content/final QC and exact-operation review before publication. Unknown targets or no unique contribution retain explicit deferred/support/already-reflected outcomes.

## 13. Strict eligibility
Strict requires lane fit, at least one valid anchor class, incremental information, decision value, plausible source direction/path, freshness, acceptable duplicate/follow-up treatment, independent cardability/full-schema viability, a **PASS** Related pre-pass, item-specific Stage B evidence targets, and machine-valid score-cap metadata.

## 14. Required strict object core
```json
{
  "spec_id": "",
  "source_story_ids": [],
  "selection_policy_version": "EMBEDDED_NEWS_VALUE_SELECTION_V4",
  "selection_route": "execution_anchor_route|structural_non_execution_route",
  "execution_credibility_gate": {},
  "independent_cardability_gate": {},
  "anchor_classes": [],
  "decision_news_value_score": 0,
  "decision_value_breakdown": {},
  "decision_value_classification": "",
  "publication_urgency": {},
  "technology_evidence_level": "not_applicable",
  "policy_stage": null,
  "novelty_cap_basis": "none",
  "systemic_scale_denominator": null,
  "denominator_gap": "required when systemic_scale_denominator is null",
  "prior_state": "",
  "new_verified_fact": "",
  "changed_judgment": "",
  "uncertainty_resolved": "",
  "remaining_uncertainty": "",
  "incremental_information": "",
  "baseline_expectation_changed": "",
  "decision_relevance": "",
  "evidence_needed_for_stage_b": [],
  "next_confirmation_points": [],
  "related_prepass": {},
  "date_role": {},
  "structural_non_execution_reason": null,
  "why_execution_event_not_required": null
}
```
The eight score components sum exactly to total. `systemic_scale_denominator` and `denominator_gap` must obey the 2/5 cap rule above. The three cap-metadata fields must obey §4.1 and the resulting component/total ceiling is machine-enforced.

### 14.1 Machine compatibility envelope — mandatory until V3 compatibility is separately migrated
The active production validator executes the V4 contract **and** the frozen V3 compatibility layer. Therefore the following fields are not optional hidden implementation details; they are part of the Stage A machine artifact until a separate atomic validator migration removes them.

#### Top-level artifact fields
Emit:

```json
{
  "stage": "A",
  "stage_a_validity_status": "PASS",
  "artifact_consistency_status": "PASS",
  "csv_schema_status": "PASS",
  "review_pool_partition_status": "PASS",
  "strict_pass_gate_metadata_status": "PASS",
  "baseline_duplicate_screen_status": "PASS",
  "run_tag": "",
  "run_label": "",
  "source_prompt_file": "docs/llm_prompts/v1/01_PROMPT_0_1_Stage_A.md",
  "source_prompt_sha256": "",
  "source_prompt_version": "STAGE_A_INTEGRATED_SELECTOR_V4_20260901",
  "source_prompt_authority": "uploaded_or_repo_source_file_prompt",
  "source_prompt_provenance_status": "PASS",
  "input_file": "",
  "baseline_file": "data/cards.full.json",
  "baseline_source_declaration": "",
  "baseline_count": 0,
  "github_main_sync_required_later": false,
  "source_universe": "",
  "story_count": 0,
  "original_status_counts": {},
  "integrity_summary": {},
  "recommended_for": [],
  "next_call_recommendation": {},
  "required_docs_check": {},
  "lane_sanity_rules_applied": [],
  "dropped_treasure_hunt": {},
  "summary": {},
  "legacy_keep": [],
  "strict_passed_spec": [],
  "review_pool": [],
  "candidate_review_pool": [],
  "watchlist_context_pool": [],
  "reject_or_support_only_pool": [],
  "review_pool_partition_summary": {},
  "review_pool_carry_forward_ledger_status": "PASS",
  "review_pool_resolution_ledger": [],
  "rejected": [],
  "existing_reinforcement": [],
  "update_specs": [],
  "support_source_only": [],
  "dropped_treasure_hunt_result": [],
  "decision_ledger": []
}
```

`story_count`, the emitted disposition pools, `summary` counts, and `decision_ledger` must reconcile exactly. Every supplied story must have one canonical disposition/ledger outcome. For Revolution, `story_count` here is the expanded frozen row count, not the raw article count. Preserve the separate article/document/discovery denominators and the exact original `raw_locator` for each original row. In `decision_ledger`, `story_id` is the frozen candidate identity; `source_origin`, `raw_locator`, `judgment_status` and `ledger_decision` bind each terminal judgment. Discovered rows must not claim a collector raw locator; if a frozen-row reference is supplied, bind `formal_input_row` (one-based) and `source_row_sha256` (exact JSONL row bytes without line ending). Legacy `upstream_labels`, `original_status_counts`, `dropped_treasure_hunt` and related V3 aliases remain compatibility records only, never a separate triage gate, sample-based replacement for individual judgment or authorization to omit original rows. `required_docs_check` records the active V4 authority/dependency set actually required by the run; it must not resurrect superseded prompt/addendum bodies as active authority.

#### Strict-item compatibility aliases
Every `strict_passed_spec[]` item must additionally carry these compatibility fields with V4-consistent semantics:

- identity/source: `spec_id`, non-empty unique `source_story_ids[]`, `source_origin`, `primary_url`, `urls[]`, `same_event_source_cluster[]` with `story_id`, `url`, `preserve_for_stage_b=true`;
- selector aliases: `enhanced_selector_precision_version="v3"`, `selector_policy_version="STRUCTURAL_NEWS_VALUE_SELECTION_V3"`, `strict_gate_check="pass"`, `format_risk_tags[]`;
- strict gate: `strict_pass_gate.status="pass"`, non-empty `reason`, `all_six_conditions_passed=true`, `anchor_supported_by_upstream_text=true`, and non-empty `why_not_review_pool`;
- execution-route aliases: `execution_anchor_type`, `execution_anchor_strength`, `structural_value_override_applied`, `structural_value_override_reason`; execution route uses non-empty execution type/strength, `structural_value_override_applied=false`, and empty override reason; structural non-execution route uses canonical empty execution type/strength, `structural_value_override_applied=true`, non-empty compatibility override reason, and `structural_selector_policy_version="STRUCTURAL_NEWS_VALUE_SELECTION_V3"`;
- baseline/risk: `baseline_relation`, `duplicate_risk`, `staleness_decision`, `source_access_risk`;
- selector-only evidence boundary: `stage_a_evidence_status="not_evidence_complete_no_fetch"`, `stage_b_evidence_package_required=true`, `primary_url_semantics="provided_source_candidate_not_evidence"`;
- source preservation/diversity: `support_source_candidates[]`, `source_domain_candidates[]`, `source_cluster_preserved=true`, `source_diversity_path` with a valid status and candidate-owner availability metadata, and `support_source_candidates_accounted=true`;
- full-artifact carry fields used by the compatibility checker: `region`, `representative_date`, `representative_source`, `source_tier_estimate`, `cat`, `sub_cat`, `signal_estimate`, `signal_rubric_estimate`, `strategic_lens[]`, `event_anchor`, `title_raw`, `summary_hint`, `context_text`, `why_now`, `market_relevance`, `source_priority_notes`, `upstream_labels`, `staleness`, `needs_review`, `review_reason`, `stage_b_requirement_note`, `structural_value_lenses[]`, `denominator_used`, `baseline_follow_up_relation`, `portfolio_coverage_contribution[]`, earnings availability/Q&A fields, `anti_bias_check`, `structural_rescue_required`, `structural_rescue_question`, `search_before_delete_status`, `technology_validation_stage`, `technology_score_cap_applied`, and `technology_validation_gap`.

#### Bounded candidate review compatibility (not strict selection)
A `candidate_review_pool[]` item that does not have a valid established execution or structural non-execution route may retain a bounded review question without asserting such a route. Emit explicit `candidate_route_readiness="pending_bounded_review_no_anchor"` for empty `anchor_classes[]`, or `candidate_route_readiness="pending_bounded_review_anchor_unresolved"` when existing provisional anchors have unknown/weak strength. For either marker, `structural_value_override_applied=null` is explicit, formal_approval=false (boolean) is explicit, and no selected route, strict gate, or strict spec identifier may be asserted, reason, promotion precondition, bounded question, action and why-not-strict are required, and at least one credibility/cardability/Related gate remains unresolved. A no-anchor item must not have a passed execution-credibility gate. The scope is retention for later 0.1P, not promotion or independent-card approval. Items with an established V3 route continue to satisfy the original complete route checks; unknown/missing markers do not bypass them. Strict items and authorized 0.1P promotions must not carry non-null candidate_route_readiness and must satisfy every normal V4/V3 route and source gate unchanged. This compatibility rule applies only to the candidate pool; it does not relax hard rejection, evidence, existing-card reinforcement, Stage B/C, or final QC.
 
These compatibility fields may mirror V4 judgments, but they may not contradict them. `selection_policy_version` and `selection_route` remain authoritative V4 policy identity; the V3-named fields exist only so the current machine checker can preserve historical source/lineage/completeness protections. A contradiction between V4 and compatibility aliases is BLOCKED.

## 15. Stage exit
For Revolution, export the complete native `decision_ledger` as JSONL without changing any row. Verify equality to the native ledger, then run `python validation_scripts/revolution_intake_check.py RAW --expected-raw-sha256 SHA --coverage COVERAGE --frozen FROZEN --decisions DECISIONS --out RECEIPT`. Require exact source/candidate identity reconciliation and preserve the receipt hashes. Keep existing V4 and V3 compatibility validators and independent editorial judgment; an identity-only PASS does not confer Stage A approval or authorize Stage B by itself.

Account for every input event. Emit strict specs, partitioned review/watch/support/reject pools, duplicate/reinforcement/update dispositions, summary counts, selection-route counts, score-band counts, anchor/lens coverage, high-value review IDs, follow-up IDs, and zero-coverage domains. Record current prompt path/SHA provenance. A missing or malformed Related pre-pass, denominator attestation, score-cap metadata, V4→V3 compatibility envelope, or integrated news-value core blocks the affected new-card Stage B recommendation. A malformed update identity, ungoverned contributor, unconfirmed target or missing research question blocks the update research queue; both routes require the complete valid Stage A artifact.

