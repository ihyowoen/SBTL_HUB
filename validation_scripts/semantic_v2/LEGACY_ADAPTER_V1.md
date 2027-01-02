# V2-05 — Legacy Fact Adapter Contract

Status: isolated shadow adapter; no active Full/Local integration.

## Input contract

The adapter accepts a structural view of the legacy 0.6 `claim_fact_binding.Fact` record plus:

- Exact `LegacySourceContext`: source ID, version ID, SHA-256, language, block ID, quote ID, decoded source text, absolute sentence start, and a required `quote_span` carrying the same source identity and quote ID. A missing quote span returns UNMAPPED.
- Explicit entity and metric Terms (metric may be derived only from one exact occurrence of the legacy label before the quantity).
- Optional Period, Event reference plus its Event definition, additional Event definitions for relation targets, typed Relations, and source-located Scope modifier nodes/edges.
- An explicit list of legacy fields that the caller has fully mapped into the V2 structures.

## Source mapping rule

Before parsing, the adapter verifies:

`decoded_text[sentence_start : sentence_start + len(legacy_sentence)] == legacy_sentence`

The sentence span must also be contained by the supplied authorized quote span, with matching source ID, version, SHA-256, language, block ID, and quote ID. If either check fails, the adapter returns UNMAPPED and does not construct a Fact or ScopeGraph. This deliberately rejects normalized, rewritten, whitespace-folded, presentation-stripped, or reconstructed sentence text unless a separate exact source map is supplied.

Quantity start/end offsets are relative to the exact legacy sentence and are converted to absolute decoded-source code-point offsets. The exact substring is parsed by V2-03; original sentence text and source bytes remain unchanged.

## Fail-closed legacy-field coverage

The adapter does not silently discard legacy fields. When any of these are present but not explicitly mapped, the Fact remains unresolved and/or the ScopeGraph contains an UNRESOLVED modifier:

- periods
- events
- negative
- conditions
- roles
- operands
- peers
- qualifiers
- recurrence
- scope

Missing entity/metric binding, missing quote ID/span, unresolved quantity parsing, missing direct or relation-target event definitions, relation actor provenance gaps, invalid quote identity, invalid source spans, or invalid scope edges also prevent ADAPTED status.

## Output

- `AdaptationResult.status`: ADAPTED, UNRESOLVED, or UNMAPPED.
- `Fact`: typed quantity expression, source spans, explicit identity/period/event/relation bindings, unresolved reasons, and pinned IR version.
- `ScopeGraph`: one Fact anchor plus explicit source-located modifier nodes and edges.
- Optional Event definition for the caller's event registry.

`compare_facts()` treats any Fact.unresolved reason as REVIEW_REQUIRED. ADAPTED is an adapter completeness state only; it is not a SUPPORTED evidence decision.

## Non-goals

- No direct import or mutation of active 0.6 modules.
- No automatic entity inference, free-text translation, period guessing, event inference, or modifier attachment by proximity.
- No changes to PR #408, card data, publication permissions, or production entrypoints.
- No activation of Full/Local shadow mode until the adapter is independently reviewed and its output is compared against the complete 0.6 fixture population.
