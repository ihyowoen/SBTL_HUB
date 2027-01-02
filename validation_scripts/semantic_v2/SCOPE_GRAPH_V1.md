# V2-04 — Explicit Modifier Scope Graph and Strict Fact Comparison

Status: additive, isolated implementation; not production-integrated.

## Purpose

The Scope Graph represents which modifiers apply to which individual Fact. It prevents a clause-level condition, approval requirement, tax basis, uncertainty, or negation from being silently dropped or attached to a neighboring amount.

The graph is not a natural-language inference engine. A caller must provide explicit source-located nodes and edges. Text proximity, shared sentences, matching keywords, or a common paragraph do not establish scope.

## Graph records

- FACT node: identifies one Fact ID and carries source spans.
- MODIFIER node: carries a ModifierKind, raw source text, canonical value when resolved, resolution state, and source spans.
- APPLIES_TO edge: the modifier qualifies the target Fact.
- INDEPENDENT_OF edge: the modifier is explicitly known not to qualify the target Fact.
- NESTED_IN edge: the source modifier is nested inside the target modifier. NESTED_IN is acyclic and each modifier has at most one immediate parent.

A resolved modifier must have a canonical value and at least one explicit fact relation. Every edge must carry its own source span; an ungrounded attachment edge is invalid. V1 permits at most one APPLIES_TO target per modifier, but the same modifier may be INDEPENDENT_OF other facts. An unresolved modifier has no resolved fact relations and makes the graph incomplete.

Every node and edge span must remain inside the graph's exact source ID, version, SHA-256, language, block ID, quote ID, and source span. A modifier cannot be both APPLIES_TO and INDEPENDENT_OF the same Fact. Scope signatures use a total deterministic ordering for nested and unnested modifiers. Fact and ScopeGraph schema versions must match; claim/evidence Fact versions and claim/evidence ScopeGraph versions must match exactly before comparison. Graph IDs and locally assigned node IDs are structural identifiers, not evidence permissions.

## Comparison contract

compare_facts() is a strict, side-effect-free V2 primitive. It compares one claim Fact and one evidence Fact across:

1. Known entity identity.
2. Known metric identity.
3. Explicit reporting period.
4. Exact typed quantity-expression structure.
5. Event actor/action/state/completion/polarity when event references are present.
6. Typed relation state and explicit Scope Graph signatures.
7. FieldRef authorization for every evidence quote span, including Fact descendants, relation actors, event actors/actions, the ScopeGraph source span, and all graph nodes and edges. FieldRef must carry exact authorized quote spans as well as quote IDs; every evidence span must be contained by one of those exact quote spans.

Decision meanings:

- SUPPORTED: every required axis matches and every evidence span is authorized.
- CONTRADICTION: same anchored scalar fact has a numerically different Decimal value with matching unit/dimension and identical resolved modifier scope, or the same event changes state while actor/action/period/transition remain identical, or an otherwise identical transition has a conflicting explicit direction.
- UNSUPPORTED: identity, period, dimensions, expression structure, relation, or scope differs.
- REVIEW_REQUIRED: a required identity, event, scope, or expression is unresolved or absent.
- INVALID_STRUCTURE: the FieldRef allowlist/quote-span set is empty, or an evidence span falls outside the exact authorized quote spans.

V1 intentionally does not infer paraphrase equivalence, translate between languages, calculate arithmetic, project range endpoints into exact values, or normalize a modifier from raw text. Unsupported transformations are not treated as equivalent.

## Integration boundary

- No changes to PR #408, #406, #405, card data, issue status, publication permissions, or production entrypoints.
- No Full/Local integration is performed in this stage.
- No parser-generated span can grant quote authority.
- A successful comparison is a deterministic IR-level result only. All semantic spans must be contained by the exact Fact source spans; the ScopeGraph source span must contain the Fact spans and share their source identity. PARTIAL, UNPARSED, or Fact.unresolved content is never promoted by signature equality. Upstream source authenticity and operational approval remain separate requirements.

## Required regressions

- One modifier bound to one fact and explicitly independent of another.
- Missing/dangling edges, duplicate IDs, cross-source spans, and nested-scope cycles.
- Unresolved modifiers block a SUPPORTED decision.
- Nested modifier hierarchy survives canonical comparison.
- Dropped tax/approval/uncertainty scope is UNSUPPORTED.
- Unauthorized quote IDs are INVALID_STRUCTURE.
- Same-identity exact scalar disagreement is CONTRADICTION; metric/period/dimension mismatch is not mislabeled as numeric contradiction.
- Planned versus completed event state is distinguished.
- Event actor/action and relation actor provenance is mandatory when those terms are present.
- Fact descendants and ScopeGraph source spans must remain inside the exact source/quote boundary.
- Equal Decimal values with different textual scale spellings compare equal.
- Scope mismatch is evaluated before scalar contradiction classification.
- PARTIAL/UNPARSED expression trees and empty SCALAR nodes cannot return SUPPORTED.
