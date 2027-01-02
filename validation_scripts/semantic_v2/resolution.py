"""Shared semantic closure checks for comparison and legacy adaptation.

An absent optional object is distinct from a supplied but unresolved object.
Identical unresolved structures are never evidence-ready merely by equality.
These checks deliberately do not infer periods, directions, or missing operands.
"""
from __future__ import annotations

from .models import Event, Expression, ExpressionKind, Period, Quantity, Relation, TermStatus


def period_resolution_issue(period: Period, label: str = "period") -> str | None:
    if period.start is None or period.end_exclusive is None:
        return f"{label}.interval_unresolved"
    return None


def _scalar_quantity(node: Expression | Quantity) -> Quantity | None:
    if isinstance(node, Quantity):
        return node
    if len(node.children) != 1:
        return None
    if node.kind is ExpressionKind.SCALAR and isinstance(node.children[0], Quantity):
        return node.children[0]
    if node.kind is ExpressionKind.ADJUSTMENT and node.sign_convention in {
        "unary_positive", "unary_negative", "accounting_negative", "grouping_parentheses",
    }:
        return _scalar_quantity(node.children[0])
    return None


def expression_resolution_issue(node: Expression | Quantity, label: str = "expression") -> str | None:
    if isinstance(node, Quantity):
        return None
    if node.kind is ExpressionKind.UNPARSED:
        return f"{label}.unparsed"
    if node.unresolved:
        return f"{label}.unresolved"
    if node.kind is ExpressionKind.SCALAR and (
        len(node.children) != 1 or not isinstance(node.children[0], Quantity)
    ):
        return f"{label}.invalid_scalar"
    if node.kind is ExpressionKind.PERCENT_OF:
        if len(node.children) != 2 or node.operand_order != (0, 1):
            return f"{label}.percent_of_operands_unresolved"
        base, ratio = map(_scalar_quantity, node.children)
        if base is None or ratio is None or ratio.dimension != "ratio" or ratio.unit != "ratio" or ratio.currency is not None:
            return f"{label}.percent_of_operand_type_unresolved"
    for index, child in enumerate(node.children):
        issue = expression_resolution_issue(child, f"{label}.child[{index}]")
        if issue is not None:
            return issue
    return None


def event_resolution_issue(event: Event, label: str = "event") -> str | None:
    if event.actor is not None and event.actor.status is not TermStatus.KNOWN:
        return f"{label}.actor_unresolved"
    if event.action.status is not TermStatus.KNOWN:
        return f"{label}.action_unresolved"
    for name in ("state", "completion", "polarity"):
        if getattr(event, name) == "unknown":
            return f"{label}.{name}_unresolved"
    for index, period in enumerate(event.periods):
        issue = period_resolution_issue(period, f"{label}.period[{index}]")
        if issue is not None:
            return issue
    if event.transition is not None:
        for name in ("before", "after", "delta"):
            endpoint = getattr(event.transition, name)
            if endpoint is not None:
                issue = expression_resolution_issue(endpoint, f"{label}.transition.{name}")
                if issue is not None:
                    return issue
    return None


def relation_resolution_issue(relation: Relation, label: str = "relation") -> str | None:
    if relation.status is not TermStatus.KNOWN:
        return f"{label}.status_unresolved"
    if relation.actor is not None and relation.actor.status is not TermStatus.KNOWN:
        return f"{label}.actor_unresolved"
    if relation.polarity == "unknown":
        return f"{label}.polarity_unresolved"
    return None
