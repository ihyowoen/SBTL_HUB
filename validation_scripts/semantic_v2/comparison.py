"""Strict, side-effect-free Fact IR comparison.

This is an isolated V2 comparison primitive. It does not replace the active
0.6 Full/Local validators and does not grant evidence authority. SUPPORTED is
possible only when a FieldRef explicitly authorizes every cited quote span.
"""
from __future__ import annotations

from decimal import Decimal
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
from .resolution import (
    event_resolution_issue,
    expression_resolution_issue as _expression_resolution_issue,
    period_resolution_issue,
    relation_resolution_issue,
)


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
        Decimal(quantity.decimal_string),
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
    if relation_resolution_issue(relation) is not None:
        return None
    actor = _term_key(relation.actor)
    target_event = None
    if relation.target_event_id is not None:
        target = (events or {}).get(relation.target_event_id)
        if not isinstance(target, Event) or target.event_id != relation.target_event_id:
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
    if event_resolution_issue(event) is not None:
        return None
    actor = _term_key(event.actor)
    action = _term_key(event.action)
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



def _append_term_provenance(term: Term | None, label: str, output: list, missing: list) -> None:
    if term is None:
        return
    if not term.spans:
        missing.append(label)
    output.extend(term.spans)


def _event_provenance(event: Event, label: str, output: list, missing: list) -> None:
    if not event.spans:
        missing.append(label)
    output.extend(event.spans)
    _append_term_provenance(event.actor, label + ".actor", output, missing)
    _append_term_provenance(event.action, label + ".action", output, missing)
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


def _same_source_identity(left, right) -> bool:
    return (
        left.source_id == right.source_id
        and left.version_id == right.version_id
        and left.source_sha256 == right.source_sha256
        and left.language == right.language
        and left.block_id == right.block_id
        and left.quote_id == right.quote_id
    )


def _span_inside_any(span, containers) -> bool:
    return any(
        _same_source_identity(span, container)
        and container.start <= span.start < span.end <= container.end
        for container in containers
    )


def _fact_provenance_issue(
    fact: Fact,
    scope_graph: ScopeGraph | None,
    events: Mapping[str, Event] | None,
    *,
    allowed_quote_ids: set[str] | None,
    allowed_quote_spans: tuple = (),
) -> str | None:
    fact_spans = tuple(fact.spans)
    missing: list[str] = []
    semantic_spans = []
    if not fact_spans:
        missing.append("fact")
    semantic_spans.extend(("fact", span) for span in fact_spans)

    for label, term in (("entity", fact.entity), ("metric", fact.metric)):
        if term is not None:
            if not term.spans:
                missing.append(label)
            semantic_spans.extend((label, span) for span in term.spans)

    if fact.period is not None:
        if not fact.period.spans:
            missing.append("period")
        semantic_spans.extend(("period", span) for span in fact.period.spans)

    if fact.expression is not None:
        expression_spans: list = []
        expression_missing: list[str] = []
        _expression_provenance(fact.expression, "expression", expression_spans, expression_missing)
        missing.extend(expression_missing)
        semantic_spans.extend(("expression", span) for span in expression_spans)

    for index, relation in enumerate(fact.relations):
        label = f"relation[{index}]"
        if not relation.spans:
            missing.append(label)
        semantic_spans.extend((label, span) for span in relation.spans)
        if relation.actor is not None:
            if not relation.actor.spans:
                missing.append(label + ".actor")
            semantic_spans.extend((label + ".actor", span) for span in relation.actor.spans)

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
        if not isinstance(event, Event) or event.event_id != event_id:
            # An unresolved reference is a semantic review condition, not
            # malformed source provenance. The event/relation comparison below
            # will fail closed with REVIEW_REQUIRED.
            continue
        event_spans: list = []
        event_missing: list[str] = []
        _event_provenance(event, f"event:{event_id}", event_spans, event_missing)
        missing.extend(event_missing)
        semantic_spans.extend((f"event:{event_id}", span) for span in event_spans)

    graph_span = None
    if scope_graph is not None:
        graph_span = scope_graph.source_span
        if not fact_spans or any(
            not _same_source_identity(fact_span, graph_span)
            or not (graph_span.start <= fact_span.start < fact_span.end <= graph_span.end)
            for fact_span in fact_spans
        ):
            missing.append("scope_graph_source_span_mismatch")
        for node in scope_graph.nodes:
            if not node.spans:
                missing.append(f"scope_node:{node.node_id}")
            semantic_spans.extend((f"scope_node:{node.node_id}", span) for span in node.spans)
        for index, edge in enumerate(scope_graph.edges):
            if not edge.spans:
                missing.append(f"scope_edge[{index}]")
            semantic_spans.extend((f"scope_edge[{index}]", span) for span in edge.spans)

    if missing:
        return missing[0]

    if allowed_quote_ids is not None and not allowed_quote_spans:
        return "authorized_quote_span_missing"

    for label, span in semantic_spans:
        if label != "fact" and not _span_inside_any(span, fact_spans):
            return f"span_outside_fact:{label}"
        if allowed_quote_ids is not None and (
            span.quote_id is None or span.quote_id not in allowed_quote_ids
        ):
            return f"unauthorized_source_span:{label}"
        if allowed_quote_ids is not None and not _span_inside_any(span, allowed_quote_spans):
            return f"span_outside_authorized_quote:{label}"

    if graph_span is not None and allowed_quote_ids is not None:
        if graph_span.quote_id is None or graph_span.quote_id not in allowed_quote_ids:
            return "unauthorized_scope_graph_source_span"
        if not _span_inside_any(graph_span, allowed_quote_spans):
            return "scope_graph_outside_authorized_quote"
    return None


def _scope_provenance_issue(fact: Fact, graph: ScopeGraph) -> str | None:
    try:
        anchor = fact_node(graph, fact.fact_id)
    except (AttributeError, KeyError, TypeError, ValueError):
        return "scope_fact_anchor_missing"
    if anchor.spans != fact.spans:
        return "scope_fact_anchor_mismatch"
    if not fact.spans or any(
        not _same_source_identity(span, graph.source_span)
        or not (graph.source_span.start <= span.start < span.end <= graph.source_span.end)
        for span in fact.spans
    ):
        return "scope_graph_source_span_mismatch"
    return None


def _transition_direction_only_mismatch(left: Expression, right: Expression) -> bool:
    return (
        left.kind is ExpressionKind.ADJUSTMENT
        and right.kind is ExpressionKind.ADJUSTMENT
        and left.basis == right.basis == "transition"
        and left.operator == right.operator
        and left.comparator in {"increase", "decrease", "unchanged"}
        and right.comparator in {"increase", "decrease", "unchanged"}
        and left.comparator != right.comparator
        and tuple(_expression_signature(x) for x in left.children)
        == tuple(_expression_signature(x) for x in right.children)
    )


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
    if not field_ref.allowed_quote_spans:
        return _finding(
            claim, field_ref, evidence, Decision.INVALID_STRUCTURE,
            "V2.AUTHORITY.QUOTE_SPAN_MISSING", ("authorized_quote_span",), rule_version,
        )
    evidence_provenance_issue = _fact_provenance_issue(
        evidence, evidence_scope, evidence_events,
        allowed_quote_ids=set(field_ref.allowed_quote_ids),
        allowed_quote_spans=field_ref.allowed_quote_spans,
    )
    if evidence_provenance_issue is not None:
        return _finding(
            claim, field_ref, evidence, Decision.INVALID_STRUCTURE,
            "V2.AUTHORITY.PROVENANCE_MISSING_OR_UNAUTHORIZED",
            (evidence_provenance_issue,), rule_version,
        )
    claim_scope_issue = _scope_provenance_issue(claim, claim_scope)
    if claim_scope_issue is not None:
        return _finding(
            claim, field_ref, evidence, Decision.REVIEW_REQUIRED,
            "V2.SCOPE.FACT_PROVENANCE_MISMATCH", (claim_scope_issue,), rule_version,
        )
    claim_provenance_issue = _fact_provenance_issue(
        claim, claim_scope, claim_events, allowed_quote_ids=None,
    )
    if claim_provenance_issue is not None:
        return _finding(
            claim, field_ref, evidence, Decision.REVIEW_REQUIRED,
            "V2.CLAIM.PROVENANCE_INVALID", (claim_provenance_issue,), rule_version,
        )
    if claim.expression is not None:
        claim_expression_issue = _expression_resolution_issue(claim.expression)
        if claim_expression_issue is not None:
            return _finding(
                claim, field_ref, evidence, Decision.REVIEW_REQUIRED,
                "V2.CLAIM.EXPRESSION_UNRESOLVED", (claim_expression_issue,), rule_version,
            )
    if evidence.expression is not None:
        evidence_expression_issue = _expression_resolution_issue(evidence.expression)
        if evidence_expression_issue is not None:
            return _finding(
                claim, field_ref, evidence, Decision.REVIEW_REQUIRED,
                "V2.EVIDENCE.EXPRESSION_UNRESOLVED", (evidence_expression_issue,), rule_version,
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

    for side, fact in (("claim", claim), ("evidence", evidence)):
        if fact.period is not None:
            period_issue = period_resolution_issue(fact.period, f"{side}.period")
            if period_issue is not None:
                return _finding(
                    claim, field_ref, evidence, Decision.REVIEW_REQUIRED,
                    "V2.PERIOD.UNRESOLVED", (period_issue,), rule_version,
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

    event_state_contradiction = False
    if (claim.event_id is None) != (evidence.event_id is None):
        return _finding(
            claim, field_ref, evidence, Decision.REVIEW_REQUIRED,
            "V2.EVENT.MISSING_ON_ONE_SIDE", ("event_state",), rule_version,
        )
    if claim.event_id is not None:
        claim_event = (claim_events or {}).get(claim.event_id)
        evidence_event = (evidence_events or {}).get(evidence.event_id)
        if (
            not isinstance(claim_event, Event)
            or claim_event.event_id != claim.event_id
            or not isinstance(evidence_event, Event)
            or evidence_event.event_id != evidence.event_id
        ):
            return _finding(
                claim, field_ref, evidence, Decision.REVIEW_REQUIRED,
                "V2.EVENT.UNRESOLVED_REFERENCE", ("event_definition",), rule_version,
            )
        for side, event in (("claim", claim_event), ("evidence", evidence_event)):
            event_issue = event_resolution_issue(event, f"{side}.event")
            if event_issue is not None:
                return _finding(
                    claim, field_ref, evidence, Decision.REVIEW_REQUIRED,
                    "V2.EVENT.UNRESOLVED_SEMANTICS", (event_issue,), rule_version,
                )
        left_event = _event_signature(claim_event)
        right_event = _event_signature(evidence_event)
        if left_event is None or right_event is None:
            return _finding(
                claim, field_ref, evidence, Decision.REVIEW_REQUIRED,
                "V2.EVENT.UNRESOLVED_TERM", ("event_actor_or_action",), rule_version,
            )
        if left_event != right_event:
            if (
                left_event[:2] == right_event[:2]
                and left_event[4] == right_event[4]
                and left_event[5:] == right_event[5:]
            ):
                event_state_contradiction = True
            else:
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

    evidence_scope_issue = _scope_provenance_issue(evidence, evidence_scope)
    if evidence_scope_issue is not None:
        return _finding(
            claim, field_ref, evidence, Decision.REVIEW_REQUIRED,
            "V2.SCOPE.FACT_PROVENANCE_MISMATCH",
            (evidence_scope_issue,), rule_version,
        )
    try:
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
    if event_state_contradiction:
        return _finding(
            claim, field_ref, evidence, Decision.CONTRADICTION,
            "V2.EVENT.STATE_CONTRADICTION", ("event_state",), rule_version,
        )

    if claim.expression is None or evidence.expression is None:
        return _finding(
            claim, field_ref, evidence, Decision.REVIEW_REQUIRED,
            "V2.EXPRESSION.MISSING", ("quantity_expression",), rule_version,
        )
    claim_expression = _expression_signature(claim.expression)
    evidence_expression = _expression_signature(evidence.expression)
    if claim_expression != evidence_expression:
        if _transition_direction_only_mismatch(claim.expression, evidence.expression):
            return _finding(
                claim, field_ref, evidence, Decision.CONTRADICTION,
                "V2.TRANSITION.DIRECTION_CONTRADICTION", ("transition_direction",), rule_version,
            )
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

    return _finding(
        claim, field_ref, evidence, Decision.SUPPORTED,
        "V2.FACT.EXACT_MATCH", (), rule_version,
    )
