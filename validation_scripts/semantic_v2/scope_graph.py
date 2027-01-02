"""Explicit modifier-to-fact scope graph utilities.

This module does not infer attachment from proximity or keywords. Callers must
supply typed nodes and explicit APPLIES_TO / INDEPENDENT_OF / NESTED_IN edges.
An unresolved modifier makes the graph incomplete and blocks semantic support.
"""
from __future__ import annotations

from .models import (
    ScopeEdgeType,
    ScopeGraph,
    ScopeNode,
    ScopeNodeKind,
)


def _node_maps(graph: ScopeGraph):
    nodes = {node.node_id: node for node in graph.nodes}
    facts = {
        node.fact_id: node
        for node in graph.nodes
        if node.node_kind is ScopeNodeKind.FACT
    }
    return nodes, facts


def fact_node(graph: ScopeGraph, fact_id: str) -> ScopeNode:
    """Return the unique graph anchor for a Fact ID."""
    _, facts = _node_maps(graph)
    try:
        return facts[fact_id]
    except KeyError as exc:
        raise KeyError(f"Fact {fact_id!r} is not represented in ScopeGraph") from exc


def modifiers_for_fact(graph: ScopeGraph, fact_id: str) -> tuple[ScopeNode, ...]:
    """Return only modifiers explicitly connected to this fact."""
    target = fact_node(graph, fact_id)
    nodes, _ = _node_maps(graph)
    attached_ids = {
        edge.source_node_id
        for edge in graph.edges
        if edge.relation is ScopeEdgeType.APPLIES_TO
        and edge.target_node_id == target.node_id
    }
    return tuple(sorted(
        (nodes[node_id] for node_id in attached_ids),
        key=lambda node: (
            node.modifier_kind.value,
            node.canonical_value or "",
            node.raw_text,
            node.node_id,
        ),
    ))


def independent_modifiers_for_fact(graph: ScopeGraph, fact_id: str) -> tuple[ScopeNode, ...]:
    """Return modifiers explicitly declared independent of this fact."""
    target = fact_node(graph, fact_id)
    nodes, _ = _node_maps(graph)
    independent_ids = {
        edge.source_node_id
        for edge in graph.edges
        if edge.relation is ScopeEdgeType.INDEPENDENT_OF
        and edge.target_node_id == target.node_id
    }
    return tuple(sorted(
        (nodes[node_id] for node_id in independent_ids),
        key=lambda node: (node.modifier_kind.value, node.raw_text, node.node_id),
    ))


def _nested_signature(node_id: str, nodes, parent_map, visiting: set[str]):
    if node_id in visiting:
        raise ValueError("cyclic scope nesting")
    node = nodes[node_id]
    if node.node_kind is not ScopeNodeKind.MODIFIER:
        raise ValueError("only modifiers can be nested")
    visiting.add(node_id)
    parent_id = parent_map.get(node_id)
    parent = None if parent_id is None else _nested_signature(parent_id, nodes, parent_map, visiting)
    visiting.remove(node_id)
    return (node.modifier_kind.value, node.canonical_value, parent)


def scope_signature(graph: ScopeGraph, fact_id: str) -> tuple:
    """Canonical, order-independent scope signature for one fact.

    Unknown or unresolved scope is never normalized away. It blocks signature
    production so a comparator cannot accidentally treat it as an empty scope.
    """
    if not graph.complete:
        raise ValueError("incomplete ScopeGraph cannot produce an evidence-ready signature")
    nodes, _ = _node_maps(graph)
    parent_map = {
        edge.source_node_id: edge.target_node_id
        for edge in graph.edges
        if edge.relation is ScopeEdgeType.NESTED_IN
    }
    attached = modifiers_for_fact(graph, fact_id)
    signatures = (
        _nested_signature(node.node_id, nodes, parent_map, set())
        for node in attached
    )
    # Parent signatures may be None or nested tuples. repr provides a total,
    # deterministic ordering without comparing unlike Python value types.
    return tuple(sorted(signatures, key=repr))
