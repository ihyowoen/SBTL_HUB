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

Every node and edge span must remain inside the graph's exact source ID, version, SHA-256, and source span. Fact and ScopeGraph schema versions must match; claim/evidence Fact versions and claim/evidence ScopeGraph versions must match exactly before comparison. Graph IDs and locally assigned node IDs are structural identifiers, not evidence permissions.

## Comparison contract

compare_facts() is a strict, side-effect-free V2 primitive. It compares one claim Fact and one evidence Fact across:

1. Known entity identity.
2. Known metric identity.
3. Explicit reporting period.
4. Exact typed quantity-expression structure.
5. Event actor/action/state/completion/polarity when event references are present.
6. Typed relation state and explicit Scope Graph signatures.
7. FieldRef authorization for every evidence quote span.

Decision meanings:

- SUPPORTED: every required axis matches and every evidence span is authorized.
- CONTRADICTION: same anchored scalar fact has a different exact value with matching unit/dimension, or the same event changes state while actor/action/period/transition remain identical.
- UNSUPPORTED: identity, period, dimensions, expression structure, relation, or scope differs.
- REVIEW_REQUIRED: a required identity, event, scope, or expression is unresolved or absent.
- INVALID_STRUCTURE: the FieldRef allowlist is empty or an evidence span is not authorized.

V1 intentionally does not infer paraphrase equivalence, translate between languages, calculate arithmetic, project range endpoints into exact values, or normalize a modifier from raw text. Unsupported transformations are not treated as equivalent.

## Integration boundary

- No changes to PR #408, #406, #405, card data, issue status, publication permissions, or production entrypoints.
- No Full/Local integration is performed in this stage.
- No parser-generated span can grant quote authority.
- A successful comparison is a deterministic IR-level result only; upstream source authenticity and operational approval remain separate requirements.

## Required regressions

- One modifier bound to one fact and explicitly independent of another.
- Missing/dangling edges, duplicate IDs, cross-source spans, and nested-scope cycles.
- Unresolved modifiers block a SUPPORTED decision.
- Nested modifier hierarchy survives canonical comparison.
- Dropped tax/approval/uncertainty scope is UNSUPPORTED.
- Unauthorized quote IDs are INVALID_STRUCTURE.
- Same-identity exact scalar disagreement is CONTRADICTION; metric/period/dimension mismatch is not mislabeled as numeric contradiction.
- Planned versus completed event state is distinguished.
