# SBTL V2 — Fact IR and lossless document parser implementation

Date: 2027-01-02  
Implementation stage: V2-01 / V2-02 / V2-03 / V2-04 / V2-05  
Base: main at 7bc64a0c7c338c2496d9f82451a9cf8414a80396  
Status: isolated implementation branch; no production integration or promotion

## Scope

This increment implements the typed, immutable Fact IR, the first lossless document-structure parser, an isolated fail-closed quantity-expression parser, and an explicit modifier Scope Graph with a strict comparison primitive. It does not replace the active 0.6 validator, change PR #408, modify card data, or authorize a merge or deployment.

The implementation is intentionally additive under validation_scripts/semantic_v2/. Existing validators and their entrypoints remain untouched.

## Implemented modules

- validation_scripts/semantic_v2/models.py
  - Immutable IRVersion, SourceSpan, FieldRef, Term, Period, Quantity, Expression, Transition, Event, Relation, Fact, and Finding records.
  - Explicit status and decision enums.
  - Exact decimal strings; exponent notation and floating-point quantities are rejected.
  - Entity and metric are separate typed terms.
  - Expression operands and operand order are explicit.
  - Planned, approved, executing, completed, and cancelled event states are distinct.
  - SCALAR expressions require exactly one Quantity child; contradictory APPLIES_TO/INDEPENDENT_OF edges to the same Fact are rejected.
  - A SUPPORTED finding requires evidence spans.
  - to_primitive() emits JSON-compatible values without mutating the IR.

- validation_scripts/semantic_v2/scope_graph.py and models.ScopeGraph
  - Represents Fact anchors and typed modifier nodes with source spans.
  - Requires explicit source-located APPLIES_TO, INDEPENDENT_OF, or NESTED_IN edges; proximity never implies attachment.
  - Supports one modifier applying to one Fact while being explicitly independent of another Fact.
  - Rejects dangling edges, cross-source/quote spans, invalid edge types, duplicate IDs, contradictory apply/independent edges to one Fact, and cyclic nesting.
  - An unresolved modifier makes the graph incomplete and prevents an evidence-ready scope signature.
- validation_scripts/semantic_v2/legacy_adapter.py
  - Adapts the existing 0.6 claim_fact_binding.Fact shape through a structural view; it does not import or modify the active validator.
  - Requires an exact decoded-source sentence match and containment inside a required authorized quote span. Missing quote spans, normalized/rewritten text, or sentences outside the quote return UNMAPPED.
  - Validates caller-supplied entity/metric/period/relation/event/actor spans against source ID, version, SHA-256, language, block, quote ID, and sentence containment.
  - Requires definitions for direct Fact event IDs and every Relation.target_event_id; relation actors and event actors/actions require source provenance.
  - Any legacy period/event/condition/negative/role/operand/peer/qualifier/recurrence/scope field not explicitly mapped remains unresolved.
  - Returns ADAPTED, UNRESOLVED, or UNMAPPED. This is a shadow bridge only; no active Full/Local wiring is enabled.
- validation_scripts/semantic_v2/comparison.py
  - Compares one claim Fact with one evidence Fact using version-compatible exact entity/metric identity, period, expression structure, event state, relation state, and Scope Graph signature.
  - Requires FieldRef authorization for every evidence quote span, including Fact descendants, relation/event actor/action terms, ScopeGraph source span, nodes, and edges; exact authorized quote spans are mandatory alongside quote IDs.
  - Blocks PARTIAL/UNPARSED expressions, validates exact Fact containment, compares scope before numeric contradiction, and uses numeric Decimal equality.
  - Exact scalar disagreement with matching dimensions and identical modifier scope is CONTRADICTION; different identity, period, or expression structure is UNSUPPORTED; unresolved semantics are REVIEW_REQUIRED.
  - Does not infer paraphrase equivalence, arithmetic equivalence, range-to-scalar projection, or modifier attachment.
  - Remains an isolated V2 primitive; it is not connected to Full/Local or the active 0.6 validator.
- validation_scripts/semantic_v2/quantity_parser.py
  - Parses one caller-located quantity-bearing source slice into a single expression tree or explicit transition.
  - Preserves exact Decimal strings, token/operator spans, scale/unit semantics, signs, ranges, uncertainty, bounds, recurrence, and stated before/after transitions.
  - Explicit transition direction is carried in the comparable expression; spaced year/month period-like strings remain ambiguous.
  - Unary/accounting sign changes use context-independent Decimal sign inversion.
  - Distinguishes PARSED, PARTIAL, AMBIGUOUS, and UNPARSED; partial operand status cannot be promoted by a compound wrapper.
  - Rejects incompatible dimensions/currencies, ambiguous scale inheritance, incomplete tax annotations, and unconsumed suffixes rather than guessing.
  - Does not assign entities, metrics, periods, evidence permissions, or compute tax/FX/arithmetic results.
- validation_scripts/semantic_v2/document_parser.py
  - Parses UTF-8 or another explicitly declared encoding from exact source bytes.
  - Computes SHA-256 over the original bytes before decoding or classification.
  - Uses half-open Unicode-code-point offsets into the decoded source.
  - Preserves physical line endings and source text exactly.
  - Classifies paragraphs, headings, list items, blockquotes, fenced code, tables, blank lines, and thematic breaks.
  - Records line marker, content, table-cell, and block spans.
  - Keeps ambiguous numeric list prefixes and numeric blockquote/comparator prefixes unresolved rather than guessing.
  - Verifies that ordered block spans partition the entire decoded source without gaps or overlaps.

## Important authority boundary

SourceSpan.quote_id is optional during parsing. A parser can locate text but cannot grant evidence authority. An upstream evidence-authority step must bind a span to an authorized quote ID and exact authorized quote span; FieldRef.allowed_quote_ids and FieldRef.allowed_quote_spans remain the field-level permission boundary.

A locally generated block ID or cell ID is only a structural locator. It is not a source ID, quote ID, approval, or evidence permission.

## Deliberate non-goals

- No entity, metric, period, event, condition, approval, or caveat is inferred by the parser. Quantity syntax is handled only by the isolated V2-03 module and does not establish semantic truth or evidence authority.
- No table-header inheritance or cross-cell fact inference is performed.
- No event, actor, metric, period, condition, approval, or caveat is inferred.
- No translation is used to fill missing terms.
- No full CommonMark or HTML DOM implementation is claimed. Unrecognized or ambiguous source structures remain verbatim and must not be treated as semantically resolved.
- The parser is not yet connected to content_enrichment_core.py, claim_fact_binding.py, Full validation, or Local validation.

## Regression coverage

The new tests are discovered by the existing run_active_workflow_tests.py because it imports all validation_scripts/tests/test_*.py modules.

- Fact IR immutability, exact decimals, ordered expressions, fiscal-period validation, event transitions, field authority, finding evidence requirements, and JSON serialization.
- Source-byte SHA-256, CRLF and no-final-newline handling, Unicode code-point offsets, exact block reconstruction, list-versus-negative distinctions, ambiguous prefixes, blockquotes, tables, escaped/code-span pipes, fenced code, and unterminated fences.

The new tests are additive. The 5,084-case legacy operator matrix and the PR #408 probe remain separate regression assets and are not represented as having passed by this implementation note.

## Acceptance boundary for this increment

V2-01 / V2-02 / V2-03 / V2-04 / V2-05 can be considered technically complete only after the branch CI has compiled the new modules, run the new Fact IR/document/quantity/Scope Graph/comparison/legacy-adapter tests and active regression, and the lossless reconstruction checks pass. This does not complete V2-06 through V2-08, does not establish semantic decision accuracy, and does not authorize production use.

### Semantic closure gate (follow-up to review of 1cf664a74a)

A present but unresolved value is not equivalent to an omitted optional axis.
`resolution.py` now shares period, expression, event and relation resolution
checks between strict comparison and the legacy adapter. Both direct event
references and relation-target events are gated before their signatures can
certify equality. Unresolved transition endpoints (including an optional but
supplied delta), unresolved event periods and unknown event state/completion/
polarity produce a hold; no numeric or date inference is introduced. An event
map key must match the referenced object's own event ID.

PERCENT_OF accepts two source-ordered operands or a single operand carrying
an explicit unresolved reason. An empty shape, a missing base presented as
complete, and a non-ratio percentage operand cannot certify support. The
one-operand partial parser representation remains lossless and review-only.
Reporting periods with both endpoints absent are valid IR observations but not
evidence-ready, whether supplied to a Fact, Event or relation-target Event.

Baseline 1cf664a74a: 112 existing V2 tests passed; the new nine test methods
reproduce 56 failing assertions/subtests on the unchanged baseline. With this
change all 121 local V2 tests pass. The test matrix exercises partial/unparsed
before/after/delta, exact and mismatched references, present vs absent period,
malformed/valid percent-of operands, and positive controls. These local results
do not stand in for the complete CI workflow or independent exact-HEAD review.
No active Full/Local integration or publication changes.
