"""Strict, side-effect-free Fact IR comparison.

This is an isolated V2 comparison primitive. It does not replace the active
0.6 Full/Local validators and does not grant evidence authority. SUPPORTED is
possible only when a FieldRef explicitly authorizes every cited quote span.
"""
from __future__ import annotations

from typing import Mapping

from .models import (
    Decision,
    Event,
    Expression,
    ExpressionKind,
    Fact,
    FieldRef,
    Finding,
    Period,
    Quantity,
    ScopeGraph,
    Relation,
    Term,
    TermStatus,
)
from .scope_graph import fact_node, scope_signature


def _term_key(term: Term | None):
    if term is None or term.status is not TermStatus.KNOWN:
        return None
    return term.kind, term.canonical_id


def _period_key(period: Period | None):
    if period is None:
        return None
    return (
        period.calendar,
        period.fiscal_year_start,
        period.start,
        period.end_exclusive,
        period.granularity,
        period.role,
    )


def _quantity_signature(quantity: Quantity):
    return (
        quantity.decimal_string,
        quantity.unit,
        quantity.currency,
        quantity.dimension,
    )


def _expression_signature(node: Expression | Quantity):
    if isinstance(node, Quantity):
        return ("QUANTITY",) + _quantity_signature(node)
    return (
        "EXPRESSION",
        node.kind.value,
        tuple(_expression_signature(child) for child in node.children),
        node.operand_order,
        node.comparator,
        node.bounds,
        node.inclusive,
        node.uncertainty,
        node.frequency,
        node.basis,
        node.operator,
        node.sign_convention,
        node.unresolved,
    )


def _simple_scalar(node: Expression | None):
    if (
        node is not None
        and node.kind is ExpressionKind.SCALAR
        and len(node.children) == 1
        and isinstance(node.children[0], Quantity)
    ):
        return node.children[0]
    return None


def _relation_signature(relation: Relation, events: Mapping[str, Event] | None):
    actor = _term_key(relation.actor)
    if relation.actor is not None and actor is None:
        return None
    if relation.status is not TermStatus.KNOWN:
        return None
    target_event = None
    if relation.target_event_id is not None:
        target = (events or {}).get(relation.target_event_id)
        if target is None:
            return None
        target_event = _event_signature(target)
        if target_event is None:
            return None
    return (
        relation.relation_type.value,
        actor,
        relation.scope,
        relation.polarity,
        relation.status.value,
        target_event,
    )


def _event_signature(event: Event):
    actor = _term_key(event.actor)
    action = _term_key(event.action)
    if event.actor is not None and actor is None:
        return None
    if action is None:
        return None
    transition = None
    if event.transition is not None:
        transition = (
            _expression_signature(event.transition.before),
            _expression_signature(event.transition.after),
            None if event.transition.delta is None else _expression_signature(event.transition.delta),
            event.transition.direction,
        )
    return (
        actor,
        action,
        event.state,
        event.completion,
        event.polarity,
        tuple(_period_key(period) for period in event.periods),
        transition,
    )


def _expression_provenance(node: Expression | Quantity, label: str, output: list, missing: list) -> None:
    if isinstance(node, Quantity):
        if not node.spans:
            missing.append(label)
        output.extend(node.spans)
        return
    if not node.spans:
        missing.append(label)
    output.extend(node.spans)
    if node.operator is not None and not node.operator_spans:
        missing.append(label + ".operator")
    output.extend(node.operator_spans)
    for index, child in enumerate(node.children):
        _expression_provenance(child, f"{label}.child[{index}]", output, missing)


def _event_provenance(event: Event, label: str, output: list, missing: list) -> None:
    if not event.spans:
        missing.append(label)
    output.extend(event.spans)
    for term_name, term in (("actor", event.actor), ("action", event.action)):
        if term is not None:
            output.extend(term.spans)
    for index, period in enumerate(event.periods):
        if not period.spans:
            missing.append(f"{label}.period[{index}]")
        output.extend(period.spans)
    if event.transition is not None:
        if not event.transition.spans:
            missing.append(label + ".transition")
        output.extend(event.transition.spans)
        _expression_provenance(event.transition.before, label + ".before", output, missing)
        _expression_provenance(event.transition.after, label + ".after", output, missing)
        if event.transition.delta is not None:
            _expression_provenance(event.transition.delta, label + ".delta", output, missing)


def _evidence_provenance_issue(
    fact: Fact,
    scope_graph,
    field_ref: FieldRef,
    events: Mapping[str, Event] | None,
) -> str | None:
    spans = []
    missing = []
    if not fact.spans:
        missing.append("fact")
    spans.extend(fact.spans)
    for label, term in (("entity", fact.entity), ("metric", fact.metric)):
        if term is not None:
            if not term.spans:
                missing.append(label)
            spans.extend(term.spans)
    if fact.period is not None:
        if not fact.period.spans:
            missing.append("period")
        spans.extend(fact.period.spans)
    if fact.expression is not None:
        _expression_provenance(fact.expression, "expression", spans, missing)
    for index, relation in enumerate(fact.relations):
        if not relation.spans:
            missing.append(f"relation[{index}]")
        spans.extend(relation.spans)
        if relation.actor is not None:
            spans.extend(relation.actor.spans)
    event_ids = []
    if fact.event_id is not None:
        event_ids.append(fact.event_id)
    event_ids.extend(
        relation.target_event_id
        for relation in fact.relations
        if relation.target_event_id is not None
    )
    for event_id in dict.fromkeys(event_ids):
        event = (events or {}).get(event_id)
        if event is not None:
            _event_provenance(event, f"event:{event_id}", spans, missing)
    if scope_graph is not None:
        for node in scope_graph.nodes:
            if not node.spans:
                missing.append(f"scope_node:{node.node_id}")
            spans.extend(node.spans)
        for index, edge in enumerate(scope_graph.edges):
            if not edge.spans:
                missing.append(f"scope_edge[{index}]")
            spans.extend(edge.spans)
    if missing:
        return missing[0]
    allowed = set(field_ref.allowed_quote_ids)
    for index, source_span in enumerate(spans):
        if source_span.quote_id is None or source_span.quote_id not in allowed:
            return f"unauthorized_source_span[{index}]"
    return None


def _finding(
    claim: Fact,
    field_ref: FieldRef,
    evidence: Fact,
    decision: Decision,
    reason_code: str,
    missing: tuple[str, ...],
    rule_version: str,
) -> Finding:
    return Finding(
        claim_id=field_ref.card_id,
        field_path=field_ref.field_path,
        decision=decision,
        reason_code=reason_code,
        claim_spans=claim.spans,
        evidence_spans=evidence.spans,
        missing=missing,
        rule_version=rule_version,
    )


def compare_facts(
    claim: Fact,
    evidence: Fact,
    *,
    claim_scope: ScopeGraph,
    evidence_scope: ScopeGraph,
    field_ref: FieldRef,
    claim_events: Mapping[str, Event] | None = None,
    evidence_events: Mapping[str, Event] | None = None,
    rule_version: str = "fact-compare-v1",
) -> Finding:
    """Compare one claim Fact with one evidence Fact under explicit scope.

    V1 deliberately supports only known entity/metric identity and exact
    expression equality. Unsupported expression transformations return
    UNSUPPORTED or REVIEW_REQUIRED; they are never inferred.
    """
    if not isinstance(claim, Fact) or not isinstance(evidence, Fact):
        raise TypeError("claim and evidence must be Fact")
    if not isinstance(field_ref, FieldRef):
        raise TypeError("field_ref must be FieldRef")
    if not isinstance(claim_scope, ScopeGraph) or not isinstance(evidence_scope, ScopeGraph):
        return _finding(
            claim, field_ref, evidence, Decision.REVIEW_REQUIRED,
            "V2.SCOPE.MISSING_GRAPH", ("scope_graph",), rule_version,
        )
    if (
        claim.version != evidence.version
        or claim_scope.version != evidence_scope.version
        or claim.version.schema_version != claim_scope.version.schema_version
        or evidence.version.schema_version != evidence_scope.version.schema_version
    ):
        return _finding(
            claim, field_ref, evidence, Decision.REVIEW_REQUIRED,
            "V2.VERSION.INCOMPATIBLE", ("matching_ir_versions",), rule_version,
        )
    if claim.unresolved or evidence.unresolved:
        unresolved = tuple(dict.fromkeys(claim.unresolved + evidence.unresolved))
        return _finding(
            claim, field_ref, evidence, Decision.REVIEW_REQUIRED,
            "V2.FACT.UNRESOLVED", unresolved, rule_version,
        )
    if not field_ref.allowed_quote_ids:
        return _finding(
            claim, field_ref, evidence, Decision.INVALID_STRUCTURE,
            "V2.AUTHORITY.EMPTY_ALLOWLIST", ("authorized_quote_id",), rule_version,
        )
    provenance_issue = _evidence_provenance_issue(
        evidence, evidence_scope, field_ref, evidence_events,
    )
    if provenance_issue is not None:
        return _finding(
            claim, field_ref, evidence, Decision.INVALID_STRUCTURE,
            "V2.AUTHORITY.PROVENANCE_MISSING_OR_UNAUTHORIZED",
            (provenance_issue,), rule_version,
        )

    for axis in ("entity", "metric"):
        left = _term_key(getattr(claim, axis))
        right = _term_key(getattr(evidence, axis))
        if left is None or right is None:
            return _finding(
                claim, field_ref, evidence, Decision.REVIEW_REQUIRED,
                "V2.IDENTITY.UNRESOLVED", (axis,), rule_version,
            )
        if left != right:
            return _finding(
                claim, field_ref, evidence, Decision.UNSUPPORTED,
                "V2.IDENTITY.MISMATCH", (axis,), rule_version,
            )

    claim_period = _period_key(claim.period)
    evidence_period = _period_key(evidence.period)
    if (claim.period is None) != (evidence.period is None):
        return _finding(
            claim, field_ref, evidence, Decision.REVIEW_REQUIRED,
            "V2.PERIOD.MISSING_ON_ONE_SIDE", ("period",), rule_version,
        )
    if claim_period != evidence_period:
        return _finding(
            claim, field_ref, evidence, Decision.UNSUPPORTED,
            "V2.PERIOD.MISMATCH", ("period",), rule_version,
        )

    if (claim.event_id is None) != (evidence.event_id is None):
        return _finding(
            claim, field_ref, evidence, Decision.REVIEW_REQUIRED,
            "V2.EVENT.MISSING_ON_ONE_SIDE", ("event_state",), rule_version,
        )
    if claim.event_id is not None:
        claim_event = (claim_events or {}).get(claim.event_id)
        evidence_event = (evidence_events or {}).get(evidence.event_id)
        if claim_event is None or evidence_event is None:
            return _finding(
                claim, field_ref, evidence, Decision.REVIEW_REQUIRED,
                "V2.EVENT.UNRESOLVED_REFERENCE", ("event_definition",), rule_version,
            )
        left_event = _event_signature(claim_event)
        right_event = _event_signature(evidence_event)
        if left_event is None or right_event is None:
            return _finding(
                claim, field_ref, evidence, Decision.REVIEW_REQUIRED,
                "V2.EVENT.UNRESOLVED_TERM", ("event_actor_or_action",), rule_version,
            )
        if left_event != right_event:
            if left_event[:2] == right_event[:2] and left_event[5:] == right_event[5:]:
                return _finding(
                    claim, field_ref, evidence, Decision.CONTRADICTION,
                    "V2.EVENT.STATE_CONTRADICTION", ("event_state",), rule_version,
                )
            return _finding(
                claim, field_ref, evidence, Decision.UNSUPPORTED,
                "V2.EVENT.MISMATCH", ("event",), rule_version,
            )

    claim_relations_raw = tuple(
        _relation_signature(x, claim_events) for x in claim.relations
    )
    evidence_relations_raw = tuple(
        _relation_signature(x, evidence_events) for x in evidence.relations
    )
    if any(item is None for item in evidence_relations_raw) or any(
        item is None for item in claim_relations_raw
    ):
        return _finding(
            claim, field_ref, evidence, Decision.REVIEW_REQUIRED,
            "V2.RELATION.UNRESOLVED", ("relation_scope",), rule_version,
        )
    claim_relations = tuple(sorted(claim_relations_raw, key=repr))
    evidence_relations = tuple(sorted(evidence_relations_raw, key=repr))
    if claim_relations != evidence_relations:
        return _finding(
            claim, field_ref, evidence, Decision.UNSUPPORTED,
            "V2.RELATION.MISMATCH", ("relation_scope",), rule_version,
        )

    if claim.expression is None or evidence.expression is None:
        return _finding(
            claim, field_ref, evidence, Decision.REVIEW_REQUIRED,
            "V2.EXPRESSION.MISSING", ("quantity_expression",), rule_version,
        )
    claim_expression = _expression_signature(claim.expression)
    evidence_expression = _expression_signature(evidence.expression)
    if claim_expression != evidence_expression:
        left_scalar = _simple_scalar(claim.expression)
        right_scalar = _simple_scalar(evidence.expression)
        if left_scalar is not None and right_scalar is not None:
            dimensions_match = (
                left_scalar.unit == right_scalar.unit
                and left_scalar.currency == right_scalar.currency
                and left_scalar.dimension == right_scalar.dimension
            )
            if not dimensions_match:
                return _finding(
                    claim, field_ref, evidence, Decision.UNSUPPORTED,
                    "V2.EXPRESSION.DIMENSION_MISMATCH", ("quantity_dimension",), rule_version,
                )
            return _finding(
                claim, field_ref, evidence, Decision.CONTRADICTION,
                "V2.EXPRESSION.VALUE_CONTRADICTION", ("quantity_value",), rule_version,
            )
        return _finding(
            claim, field_ref, evidence, Decision.UNSUPPORTED,
            "V2.EXPRESSION.STRUCTURE_MISMATCH", ("expression_structure",), rule_version,
        )

    try:
        claim_anchor = fact_node(claim_scope, claim.fact_id)
        evidence_anchor = fact_node(evidence_scope, evidence.fact_id)
        if claim_anchor.spans != claim.spans or evidence_anchor.spans != evidence.spans:
            return _finding(
                claim, field_ref, evidence, Decision.REVIEW_REQUIRED,
                "V2.SCOPE.FACT_PROVENANCE_MISMATCH", ("fact_scope_provenance",), rule_version,
            )
        claim_scope_key = scope_signature(claim_scope, claim.fact_id)
        evidence_scope_key = scope_signature(evidence_scope, evidence.fact_id)
    except (AttributeError, KeyError, TypeError, ValueError):
        return _finding(
            claim, field_ref, evidence, Decision.REVIEW_REQUIRED,
            "V2.SCOPE.UNRESOLVED", ("modifier_attachment",), rule_version,
        )
    if claim_scope_key != evidence_scope_key:
        return _finding(
            claim, field_ref, evidence, Decision.UNSUPPORTED,
            "V2.SCOPE.MISMATCH", ("modifier_scope",), rule_version,
        )

    return _finding(
        claim, field_ref, evidence, Decision.SUPPORTED,
        "V2.FACT.EXACT_MATCH", (), rule_version,
    )
