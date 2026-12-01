# Card Incremental Run Contract V2

**Status:** `ACTIVE_CANONICAL`  
**Version:** `CARD_INCREMENTAL_RUN_V2_20261202_R4`

## 1. Scope

This contract owns **formal Prompt 0.8 card-run mutation** after a completed formal editorial workflow. Manual direct-add is a separate governed mutation mode and is not a card-run impersonation.

## 2. Canonical ownership

- `data/cards.full.json` = sole canonical inventory;
- `public/data/cards.json` = deterministic lean projection;
- every mutation locks exact base main commit SHA, full blob SHA, and before count;
- stale local/downloaded copies are never mutation baselines.

## 3. Formal ordinary operations

Allowed:

- `insert` — independently cardable new event/follow-up/program-lineage card;
- `update` — bounded declared field changes to an existing represented event;
- `related_add` — verified direct lineage edge.

Not ordinary:

- card deletion;
- `related_remove`;
- silent replacement;
- undeclared existing-card modification;
- legacy dangling-edge cleanup.

Those require separately scoped remediation/migration and explicit approval.

## 4. Insert/update distinction

Use update when the represented event remains the same and new evidence corrects/completes it without independent follow-up cardability.

Use insert for a distinct material event or direct follow-up that passed lineage/cardability/addability. A newer article alone is reinforcement, not insert.

## 5. Related

`related_add` requires source/target production IDs or a pre-0.8 provisional mapping that is resolved before canonical write, relation type, direct-lineage reason, and evidence. Shared actor/topic/chemistry/geography is insufficient. Existing edges are preserved by default.

## 6. Run artifact

The formal card-run records run ID, exact base SHAs/count, declared operations, expected after count, stage/audit references including 0.0D/0.0C/0.7C, Related ID-resolution ledger, and apply/validator results required by current machine schema.

Its `audit_refs[]` must also contain **exactly one** Prompt 0.8 JSON artifact with `stage: "0.8"`. That artifact must carry exact `run_id`, `base_main_commit_sha`, and `base_full_blob_sha` bindings, passing `github_main_sync_gate` and `lineage_merge_gate`, and the final `github_merge_ready[]` item set. An unreferenced, duplicate, stale, or prose-only 0.8 result cannot authorize merge.

### 6.1 Per-operation stage-chain binding
Every formal `insert`, `update`, and `related_add` operation must prove the complete ordinary editorial chain for the same governed candidate identity:

`A → B → C → 0.4 → 0.5 → 0.6 → 0.7`

`0.2R` and `0.3R` are conditional repair artifacts and never substitute for the re-established B/C outputs. A formal stage artifact must declare its ordinary `stage`; an unknown or repair/revise stage marker may not be reclassified from a bucket name. Run-level 0.0D, 0.0C, and 0.7C remain separately bound governance artifacts.

For each operation:

- every mandatory stage must be represented in that operation's own `stage_artifacts[]`;
- every A/B/C/0.4/0.5/0.6/0.7 artifact must carry exact `run_id`, `base_main_commit_sha`, and `base_full_blob_sha` equal to the card run; stale artifacts from another run/baseline are invalid even if their candidate ID matches;
- Stage A must pass both the V4 Stage A contract and the authoritative lineage/compatibility gate;
- B/C/0.4/0.5/0.6/0.7 artifacts must pass their stage-output machine contract, including required **values**, not merely the presence of field names;
- all seven stage outputs must contain the same route-specific identity: new-card/Related `source_spec_id` (`spec_id` at Stage A), or the current published-card `update_spec_id` defined in §6.4;
- an insert binds to required `card.source_spec_id`;
- a current published-card update binds to its own `update_spec_id`, exact target, contributor set and baseline snapshot under §6.4; the target's original `source_spec_id` remains immutable provenance and is never invented for a legacy card. Historical locked policies without the §6.4 marker retain their earlier identity contract; they cannot authorize a new-policy update;
- a Related addition normally binds to a governed endpoint `source_spec_id`. If neither legacy endpoint carries one, the operation must declare both `source_spec_id` and `identity_card_id`, where `identity_card_id` equals `source_id` or `target_id`; the declared candidate identity must then be present in every A→0.7 artifact. If an endpoint identity exists, any declared `source_spec_id` must match one of the governed endpoints;
- the Related operation's target/type/reason and declared semantic metadata must agree with the same candidate's Related decisions preserved through the stage chain.

A passing artifact for another candidate cannot authorize an operation. A global Stage A count cannot satisfy another operation. Missing stage, stale run/baseline binding, missing candidate identity, cross-candidate artifact reuse, or Related-semantic mismatch is merge-blocking.

### 6.2 0.0D/0.0C production reconciliation
The formal gate must validate—not merely trust—the detailed preflight/discovery conclusions:

- 0.0D exact main/full SHA bindings; `active_canonical_paths` must exactly equal the current lifecycle registry's `active_canonical + active_named_prompts`; `active_validator_contract_paths` must exactly equal `active_validator_contracts`; applicable remediation/migration must exactly equal `open_remediations + activation_required_migrations`; `active_full_read_count` must equal that exact unique active/dependency closure; classified count equals inventory count; all defect/conflict/unread/unclassified ledgers are empty on PASS; active override/addendum count is zero; embedded Stage A news-value verification is true; compatibility booleans agree with the detailed ledgers.
- 0.0C exact 0.0D/full bindings; regional matrix and topic matrix must include every axis in `schemas/workflow-v4-coverage-axes.json`; each required axis must terminate as `searched` or `blocked` (with reason when blocked); every original/discovered candidate is present in the expanded-universe ledger; every expanded candidate has exactly one terminal disposition; terminal rows for unknown candidates are forbidden; only then may `original_input_accounted=true` and `stage_a_authorized=true` authorize Stage A.

### 6.3 Post-resolution Prompt 0.8 semantic gate

Before byte-exact apply verification, the production workflow constructs a JSON Prompt 0.8 identity ledger with two explicit sets:

```json
{
  "schema": "prompt_0_8_current_run_id_ledger_v1",
  "ids": ["<inserted-or-materially-updated-final-ID>"],
  "operation_ids": ["<all-governed-operation-final-IDs>"]
}
```

- `ids[]` is the **strict card-wide current-run QC scope**: final inserted IDs and materially updated IDs only.
- `operation_ids[]` is the **formal operation identity set**: `ids[]` plus the single governed identity endpoint for each `related_add`.
- every ID in both sets must resolve exactly once in `data/cards.full.json`;
- `github_merge_ready[]` in the single bound Prompt 0.8 artifact must equal `operation_ids[]` exactly;
- for Related operations the governed endpoint is resolved from `identity_card_id`, canonical/declared `source_spec_id`, or another unambiguous current-run identity rule.

A reciprocal Related patch to an unchanged legacy predecessor/program card does **not** add that legacy mirror endpoint to `ids[]` merely because its canonical Related representation is patched. The Related edge itself is still validated through the operation-bound A→0.7 semantic chain and the exact `operation_ids[]`/`github_merge_ready[]` identity proof. This prevents pre-V3 legacy cards from being falsely treated as newly authored current-run cards solely because they receive a reciprocal mirror patch.

When `ids[]` is non-empty, the workflow executes against the materialized final graph:

```text
python validation_scripts/related_lifecycle_check.py data/cards.full.json --require-contract --new-id-file <ID_LEDGER_JSON>
python validation_scripts/evidence_qc_v8_check.py data/cards.full.json --new-id-file <ID_LEDGER_JSON>
python validation_scripts/date_role_freshness_check.py data/cards.full.json --require-date-role --new-id-file <ID_LEDGER_JSON>
```

A relation-only formal run may have empty `ids[]` but must still have a non-empty governed `operation_ids[]`; in that narrow case the three card-wide strict current-run validators are not run over unchanged legacy patch-only endpoints. The Prompt 0.8 artifact checker always runs:

```text
python validation_scripts/stage_artifact_contract_check.py 0.8 <BOUND_STAGE_0_8_AUDIT_ARTIFACT>
```

The 0.8 gate must not use `--allow-provisional-related`. All current-run relation targets are final production IDs at merge prep. The repository workflow—not prompt prose alone—must enforce this sequence.

The runtime logic is implemented in executable helpers rather than untested inline workflow heredocs:

- `scripts/validate_prompt_0_8_semantic_gate.mjs` — derives JSON identity scopes and binds the exact Prompt 0.8 item set;
- `scripts/validate_card_run_audits_dispatch.mjs` — dispatches the single `stage: "0.8"` artifact away from true `card_run_audit_v1` references and validates the latter using a repository-relative ephemeral run;
- both helpers provide `--self-test` and are exercised by durable semantic regression tests.

### 6.4 Native published-card update contract

Contract marker: `PUBLISHED_CARD_UPDATE_V1`. A formal run whose locked `docs/CARD_INCREMENTAL_RUN_CONTRACT.md` contains this marker must use the native route for every `operations.update[]` entry. A caller cannot disable the contract by omitting metadata. Historical replay retains its locked policy; this does not transfer historical approval to current work.

Stage A retains each contributor in `existing_reinforcement[]` and emits a separate `update_specs[]` research queue. This is a reference to the governed source identities, not a second disposition or a fake `strict_passed_spec`. Each contributor must already match the exact published target in `baseline_match[]`; unresolved targets remain deferred. Combine multiple contributing stories for one published target into one update proposal. Require a concrete reason, nonempty `update_actions[]` from `add_source|correct_fact|expand_context`, and item-specific `evidence_needed_for_stage_b`. Stage A authorizes research only.

Every update selection and downstream B/C/0.4/0.5/0.6/0.7/0.8 row carries this immutable tuple:

| Field | Meaning |
|---|---|
| `operation_type` | Exactly `update_published_card` |
| `update_spec_id` | Unique current proposal identity, distinct from original/new-card selection IDs |
| `target_card_id` | Exact existing production ID |
| `target_source_spec_id` | Original target `source_spec_id`, or explicit `null` when absent |
| `contributor_story_ids[]` | Nonempty unique exact governed reinforcement story IDs |
| `baseline_card_sha256` | Hash of the entire locked baseline target object |

If a row also carries `source_spec_id`, it must equal original target provenance. The full card must preserve whether that field was present; an absent original identity remains absent. Do not substitute `update_spec_id` into the target's provenance.

The canonical card digest is UTF-8 compact JSON with recursively sorted object keys, array order preserved, literal Unicode, integral floats normalized to integers and non-finite values rejected. Use the single implementation `python validation_scripts/published_update_contract.py --hash-card < comparison_card.json`. This object hash differs from a file's raw-byte SHA-256; preserve both when the handoff requires both.

B accounts for `strict_passed_spec[]` and `update_specs[]` separately. The update output stays in the ordinary `draft_cards`/blocked accounting. C uses the ordinary independent `accepted_fact_safe`/revise/reject/support/defer outcomes. B/C must verify full sources, claim spans, date/Related interpretation, target comparison and all changed fields. New-card independent-cardability/novelty metadata applies to new-card selection; update review instead proves a justified correction or unique evidence/context contribution to the represented event. Evidence quality, source diversity, fact safety, writing, independent review, V5 enrichment and final QC remain required.

Every submitted native update B–0.8 row includes complete `card_after`, not a partial patch. Semantic visible/evidence/date/lineage fields repeated at row level must equal `card_after`. Current-stage flags belong to the stage row: historical `state` or approval flags inside a baseline card are not current B/C approval. B-2 `writing.json` carries this same full proposed card. `field_changes[]` accounts for every changed top-level field with actual before/after values, `before_present`, `after_present` and supporting source IDs, including metadata and removals. C must review that exact full B card; it cannot silently edit it while retaining the B approval tuple.

`operations.update[]` contains existing `id`, `changes`, `reason`, `stage_artifacts`, `evidence_refs`, plus all of `update_spec_id`, `contributor_story_ids`, `baseline_card_sha256`, `editorial_handoff_ref`. The optional operation `source_spec_id` is only original target provenance. The handoff reference names a repository JSON object:

```json
{"schema":"published_update_handoff_v1","author_dir":"runs/<run>/updates/<update>/author","review_dir":"runs/<run>/updates/<update>/review"}
```

Those directories contain the exact Stage B author and Stage C independent review package required by the named prompts. The binding gate validates the complete handoff, exact native B/C file identities and recorded source-first review, and reruns the native B/C checks. A supplementary `PASS_HANDOFF_BINDING_ONLY` alone cannot authorize publication.

0.4 retains the single `addable_merge_safe[]` bucket and uses `addability_outcome: "update_merge_safe"` for a valid current-baseline update. The same downstream passing buckets apply. At 0.6/0.7, `card_after` must equal the actual operation materialized against the locked target before separate Related patches. At 0.8 it must equal the final canonical card after all separately governed `related_add` patches. The update operation cannot mutate `id`, `source_spec_id`, `related`, `related_ids` or `related_lineage`; legacy relation-container migration remains separately governed.

0.7C reconciles every contributor/target decision. Each native `published_update` target decision identifies its exact `update_spec_id`, and the contributor membership must equal the operation and Stage A proposal. Every native update requires `SIX_ROUND_OPERATION_BINDING_V1` even when its baseline predates the native-route marker. All six rounds review the exact operations and byte-bound stage/handoff evidence. The union of six-round checked references includes every operation stage artifact, `editorial_handoff_ref`, all six author JSON files (`selection_spec.json`, `research.json`, `writing.json`, `stage_b.partition.json`, `checks.json`, `comparison_card.json`), and the three review JSON files (`stage_c.partition.json`, `decision.json`, `native_receipt.json`). The completeness author identities include the actual researcher/writer/author execution identities from the handoff, and its reviewer is separate from all authors. Source-first records and native logs remain bound through the exact handoff receipts. A no-op is not an update: use evidence-backed `already_reflected`/`support_only`/comparison/defer accounting with reasons and reopen conditions where needed. The allowed no-change exception at 0.6 means no additional visible-copy change from upstream; it never exempts an operation from making a real baseline-to-result change.

Missing evidence, stale B/C or baseline, changed contributors/target, undeclared materialized fields, stale 0.7C operations, or unequal final `card_after` block publication. Corrections that change event identity return upstream for classification and independent review; they cannot borrow an earlier same-event approval. All materially updated target IDs remain in the full evidence/date/Related 0.8 QC scope.

## 7. Baseline moved

If current main/full differs from the declared baseline, stop with `BLOCKED_BASELINE_MOVED_REBASE_REQUIRED`. Revalidate duplicate/update/follow-up/Related/addability against the new baseline before applying.

## 8. Declared diff

Prove all inserts are new, updates target existing IDs and only declared fields change, no existing card/Related edge disappears, all new relations resolve, no new dangling/self/duplicate relation appears, counts reconcile, canonical remains latest-first, and lean regenerates exactly.

Each formal insert must also use a `source_spec_id` that is unique within the run and absent from the declared-baseline canonical inventory. One reviewed source identity cannot materialize as multiple canonical cards.

Any undeclared change blocks merge.

## 9. One PR boundary

Default formal run: one governed card-run manifest plus the committed canonical full/lean outputs and required audit artifacts under the current workflow contract. Do not mix formal card-run with manual direct-add or a dedicated migration in one data PR.

## 10. Apply order

`re-lock baseline → validate registry-bound 0.0D → validate mandatory-axis 0.0C → validate current-run/baseline-bound candidate A→0.7 chains → validate 0.7C → validate operations → apply updates → apply inserts → resolve/apply Related additions → construct JSON strict-ID ledger + operation identity set → run post-resolution 0.8 semantic gate → validate declared diff → write/verify full → generate/verify lean → PR review → merge → 0.9`.

## 11. Manual direct-add boundary

Already-reviewed bounded changes may instead use `MANUAL_DIRECT_ADD_V2`. That mode declares its own editorial attestation and mutation scope and explicitly states `formal_full_run_claimed=false`. It does not require fake Stage A/B/C/0.7C/0.8 artifacts. A V2 manifest must declare at least one actual `add`, `update`, or `id_migration`; a timestamp-only/no-op direct-add is invalid.

Historical `MANUAL_DIRECT_ADD_V1` records are audit-only. Rename/delete/preservation grandfathering is based on the **base revision already being V1**; a V2 record may not be downgraded into V1. This lifecycle rule is implemented once in `scripts/manual_direct_add_v1_history.mjs` and consumed by both direct-add workflows.

## 12. Completion

`github_merge_ready` is not `production_verified`. A formal run ends only after Prompt 0.9 verifies intended main and required production surfaces.
