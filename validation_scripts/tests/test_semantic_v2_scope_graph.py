"""Scope graph and strict Fact comparison regressions for V2-04."""

import unittest
from dataclasses import replace
from hashlib import sha256

from validation_scripts.semantic_v2.models import (
    Decision,
    Event,
    Expression,
    ExpressionKind,
    Fact,
    FieldRef,
    IRVersion,
    ModifierKind,
    Period,
    Quantity,
    Relation,
    RelationType,
    ScopeEdge,
    ScopeEdgeType,
    ScopeGraph,
    ScopeNode,
    ScopeNodeKind,
    ScopeResolution,
    SourceSpan,
    Term,
    TermStatus,
)
from validation_scripts.semantic_v2.scope_graph import (
    independent_modifiers_for_fact,
    modifiers_for_fact,
    scope_signature,
)
from validation_scripts.semantic_v2.comparison import compare_facts


VERSION = IRVersion("fact-ir-v1", "scope-extractor-v1", "scope-rules-v1")
SHA = sha256(b"scope-graph-test-source").hexdigest()


def span(source_id, start=0, end=100, quote_id=None):
    return SourceSpan(
        source_id=source_id,
        version_id="v1",
        source_sha256=SHA,
        start=start,
        end=end,
        language="ko",
        block_id="block-1",
        quote_id=quote_id,
    )


def known_term(kind, raw, canonical):
    return Term(kind, TermStatus.KNOWN, raw, canonical, (span("claim", 1, 3),))


def make_fact(fact_id, source_id, *, quote_id=None, value="300000000", metric="metric:investment", period=None, event_id=None):
    source_span = span(source_id, 0, 100, quote_id)
    evidence_span = span(source_id, 10, 20, quote_id)
    entity = Term("entity", TermStatus.KNOWN, "A사", "entity:A", (evidence_span,))
    metric_term = Term("metric", TermStatus.KNOWN, "투자액", metric, (evidence_span,))
    quantity = Quantity(value, "KRW", "KRW", "억원", "currency", (evidence_span,))
    expression = Expression(
        ExpressionKind.SCALAR,
        children=(quantity,),
        spans=(evidence_span,),
    )
    fact = Fact(
        fact_id=fact_id,
        entity=entity,
        metric=metric_term,
        period=period,
        expression=expression,
        event_id=event_id,
        relations=(),
        spans=(evidence_span,),
    )
    fact_node = ScopeNode(
        node_id=f"fact:{fact_id}",
        node_kind=ScopeNodeKind.FACT,
        raw_text="",
        spans=(evidence_span,),
        fact_id=fact_id,
    )
    graph = ScopeGraph(
        graph_id=f"graph:{fact_id}",
        version=VERSION,
        source_span=source_span,
        nodes=(fact_node,),
        edges=(),
    )
    return fact, graph


def add_bound_modifier(graph, fact_id, *, node_id="modifier:tax", kind=ModifierKind.TAX_BASIS, raw="부가세 별도", canonical="tax:excluded"):
    fact_node = next(node for node in graph.nodes if node.fact_id == fact_id)
    modifier = ScopeNode(
        node_id=node_id,
        node_kind=ScopeNodeKind.MODIFIER,
        raw_text=raw,
        spans=(span(graph.source_span.source_id, 16, 19, graph.source_span.quote_id),),
        modifier_kind=kind,
        resolution=ScopeResolution.RESOLVED,
        canonical_value=canonical,
    )
    edge = ScopeEdge(modifier.node_id, fact_node.node_id, ScopeEdgeType.APPLIES_TO, (modifier.spans[0],))
    return ScopeGraph(
        graph_id=graph.graph_id,
        version=graph.version,
        source_span=graph.source_span,
        nodes=graph.nodes + (modifier,),
        edges=graph.edges + (edge,),
        unresolved=graph.unresolved,
    )


class ScopeGraphTests(unittest.TestCase):
    def test_bound_modifier_requires_exactly_one_fact_target(self):
        source = span("source")
        fact_node = ScopeNode("fact:f1", ScopeNodeKind.FACT, "", (span("source", 1, 10),), fact_id="f1")
        modifier = ScopeNode(
            "m1", ScopeNodeKind.MODIFIER, "세전", (span("source", 11, 13),),
            modifier_kind=ModifierKind.TAX_BASIS,
            resolution=ScopeResolution.RESOLVED,
            canonical_value="tax:gross",
        )
        with self.assertRaisesRegex(ValueError, "explicit fact relation"):
            ScopeGraph("g1", VERSION, source, (fact_node, modifier), ())

    def test_one_modifier_can_apply_to_one_fact_and_be_independent_of_another(self):
        source = span("source")
        fact_a = ScopeNode("fact:a", ScopeNodeKind.FACT, "", (span("source", 1, 10),), fact_id="a")
        fact_b = ScopeNode("fact:b", ScopeNodeKind.FACT, "", (span("source", 11, 20),), fact_id="b")
        modifier = ScopeNode(
            "m1", ScopeNodeKind.MODIFIER, "이사회 승인 대기",
            (span("source", 21, 31),),
            modifier_kind=ModifierKind.APPROVAL,
            resolution=ScopeResolution.RESOLVED,
            canonical_value="approval:pending",
        )
        graph = ScopeGraph(
            "g1", VERSION, source, (fact_a, fact_b, modifier),
            (
                ScopeEdge("m1", "fact:a", ScopeEdgeType.INDEPENDENT_OF, (modifier.spans[0],)),
                ScopeEdge("m1", "fact:b", ScopeEdgeType.APPLIES_TO, (modifier.spans[0],)),
            ),
        )
        self.assertEqual(modifiers_for_fact(graph, "a"), ())
        self.assertEqual(independent_modifiers_for_fact(graph, "a"), (modifier,))
        self.assertEqual(modifiers_for_fact(graph, "b"), (modifier,))

    def test_unresolved_modifier_makes_graph_incomplete(self):
        source = span("source")
        fact_node = ScopeNode("fact:f1", ScopeNodeKind.FACT, "", (span("source", 1, 10),), fact_id="f1")
        modifier = ScopeNode(
            "m1", ScopeNodeKind.MODIFIER, "별도 조건 미확인",
            (span("source", 11, 20),),
            modifier_kind=ModifierKind.OTHER,
            resolution=ScopeResolution.UNRESOLVED,
        )
        graph = ScopeGraph("g1", VERSION, source, (fact_node, modifier), ())
        self.assertFalse(graph.complete)
        with self.assertRaisesRegex(ValueError, "incomplete"):
            scope_signature(graph, "f1")

    def test_nested_modifier_scope_is_retained_in_signature(self):
        source = span("source")
        fact_node = ScopeNode("fact:f1", ScopeNodeKind.FACT, "", (span("source", 1, 10),), fact_id="f1")
        outer = ScopeNode(
            "m:outer", ScopeNodeKind.MODIFIER, "계약 조건",
            (span("source", 11, 15),), modifier_kind=ModifierKind.CONDITION,
            resolution=ScopeResolution.RESOLVED, canonical_value="condition:contract",
        )
        inner = ScopeNode(
            "m:inner", ScopeNodeKind.MODIFIER, "이사회 승인 대기",
            (span("source", 16, 25),), modifier_kind=ModifierKind.APPROVAL,
            resolution=ScopeResolution.RESOLVED, canonical_value="approval:pending",
        )
        graph = ScopeGraph(
            "g1", VERSION, source, (fact_node, outer, inner),
            (
                ScopeEdge("m:outer", "fact:f1", ScopeEdgeType.APPLIES_TO, (outer.spans[0],)),
                ScopeEdge("m:inner", "fact:f1", ScopeEdgeType.APPLIES_TO, (inner.spans[0],)),
                ScopeEdge("m:inner", "m:outer", ScopeEdgeType.NESTED_IN, (inner.spans[0],)),
            ),
        )
        inner_sibling = ScopeNode(
            "m:inner-sibling", ScopeNodeKind.MODIFIER, "다른 승인 대기",
            (span("source", 26, 34),), modifier_kind=ModifierKind.APPROVAL,
            resolution=ScopeResolution.RESOLVED, canonical_value="approval:pending",
        )
        graph = ScopeGraph(
            "g1", VERSION, source, (fact_node, outer, inner, inner_sibling),
            (
                ScopeEdge("m:outer", "fact:f1", ScopeEdgeType.APPLIES_TO, (outer.spans[0],)),
                ScopeEdge("m:inner", "fact:f1", ScopeEdgeType.APPLIES_TO, (inner.spans[0],)),
                ScopeEdge("m:inner", "m:outer", ScopeEdgeType.NESTED_IN, (inner.spans[0],)),
                ScopeEdge("m:inner-sibling", "fact:f1", ScopeEdgeType.APPLIES_TO, (inner_sibling.spans[0],)),
            ),
        )
        signature = scope_signature(graph, "f1")
        self.assertEqual(len(signature), 3)
        inner_sig = next(item for item in signature if item[0] == "APPROVAL" and item[2] is not None)
        self.assertEqual(inner_sig[2][0], "CONDITION")

    def test_nested_scope_cycles_are_rejected(self):
        source = span("source")
        fact_node = ScopeNode("fact:f1", ScopeNodeKind.FACT, "", (span("source", 1, 10),), fact_id="f1")
        a = ScopeNode(
            "m:a", ScopeNodeKind.MODIFIER, "A", (span("source", 11, 12),),
            modifier_kind=ModifierKind.CONDITION,
            resolution=ScopeResolution.RESOLVED,
            canonical_value="a",
        )
        b = ScopeNode(
            "m:b", ScopeNodeKind.MODIFIER, "B", (span("source", 13, 14),),
            modifier_kind=ModifierKind.APPROVAL,
            resolution=ScopeResolution.RESOLVED,
            canonical_value="b",
        )
        with self.assertRaisesRegex(ValueError, "acyclic"):
            ScopeGraph(
                "g1", VERSION, source, (fact_node, a, b),
                (
                    ScopeEdge("m:a", "fact:f1", ScopeEdgeType.APPLIES_TO, (a.spans[0],)),
                    ScopeEdge("m:b", "fact:f1", ScopeEdgeType.APPLIES_TO, (b.spans[0],)),
                    ScopeEdge("m:a", "m:b", ScopeEdgeType.NESTED_IN, (a.spans[0],)),
                    ScopeEdge("m:b", "m:a", ScopeEdgeType.NESTED_IN, (b.spans[0],)),
                ),
            )

    def test_modifier_cannot_both_apply_to_and_be_independent_of_same_fact(self):
        source = span("source")
        fact_node = ScopeNode("fact:f1", ScopeNodeKind.FACT, "", (span("source", 1, 10),), fact_id="f1")
        modifier = ScopeNode(
            "m1", ScopeNodeKind.MODIFIER, "세전",
            (span("source", 11, 13),), modifier_kind=ModifierKind.TAX_BASIS,
            resolution=ScopeResolution.RESOLVED, canonical_value="tax:gross",
        )
        with self.assertRaisesRegex(ValueError, "both apply to and be independent"):
            ScopeGraph(
                "g1", VERSION, source, (fact_node, modifier),
                (
                    ScopeEdge("m1", "fact:f1", ScopeEdgeType.APPLIES_TO, (modifier.spans[0],)),
                    ScopeEdge("m1", "fact:f1", ScopeEdgeType.INDEPENDENT_OF, (modifier.spans[0],)),
                ),
            )

    def test_scope_graph_rejects_quote_identity_mismatch(self):
        source = span("source", 0, 100, "q-authorized")
        fact_node = ScopeNode(
            "fact:f1", ScopeNodeKind.FACT, "",
            (span("source", 1, 10, "q-other"),), fact_id="f1",
        )
        with self.assertRaisesRegex(ValueError, "scope provenance"):
            ScopeGraph("g1", VERSION, source, (fact_node,), ())

    def test_scope_edges_require_source_provenance(self):
        with self.assertRaisesRegex(ValueError, "source provenance"):
            ScopeEdge("m1", "fact:f1", ScopeEdgeType.APPLIES_TO)

    def test_dangling_or_cross_type_edges_are_rejected(self):
        source = span("source")
        fact_node = ScopeNode("fact:f1", ScopeNodeKind.FACT, "", (span("source", 1, 10),), fact_id="f1")
        with self.assertRaisesRegex(ValueError, "unknown node"):
            ScopeGraph("g1", VERSION, source, (fact_node,), (ScopeEdge("missing", "fact:f1", ScopeEdgeType.APPLIES_TO, (span("source", 11, 12),)),))


class FactComparisonTests(unittest.TestCase):
    def setUp(self):
        self.claim, self.claim_graph = make_fact("claim-1", "claim")
        self.evidence, self.evidence_graph = make_fact("evidence-1", "evidence", quote_id="q-1")
        self.field_ref = FieldRef(
            "card-1", "0.6", "fact", ("q-1",), "authority-v1",
            allowed_quote_spans=(span("evidence", 0, 100, "q-1"),),
        )

    def compare(self, claim=None, evidence=None, claim_scope=None, evidence_scope=None, **kwargs):
        selected_evidence_scope = evidence_scope or self.evidence_graph
        field_ref = self.field_ref
        if selected_evidence_scope.source_span.quote_id in field_ref.allowed_quote_ids:
            field_ref = replace(
                field_ref,
                allowed_quote_spans=(selected_evidence_scope.source_span,),
            )
        return compare_facts(
            claim or self.claim,
            evidence or self.evidence,
            claim_scope=claim_scope or self.claim_graph,
            evidence_scope=selected_evidence_scope,
            field_ref=field_ref,
            **kwargs,
        )

    def test_fact_level_unresolved_reasons_block_supported_decision(self):
        unresolved_evidence = replace(
            self.evidence,
            unresolved=("legacy_scope_not_mapped",),
        )
        result = self.compare(evidence=unresolved_evidence)
        self.assertEqual(result.decision, Decision.REVIEW_REQUIRED)
        self.assertEqual(result.reason_code, "V2.FACT.UNRESOLVED")
        self.assertIn("legacy_scope_not_mapped", result.missing)

    def test_incompatible_fact_or_scope_ir_versions_block_comparison(self):
        newer_fact = replace(
            self.claim,
            version=IRVersion("fact-ir-v2", "fact-extractor-v2", "fact-rules-v2"),
        )
        result = self.compare(claim=newer_fact)
        self.assertEqual(result.decision, Decision.REVIEW_REQUIRED)
        self.assertEqual(result.reason_code, "V2.VERSION.INCOMPATIBLE")

        newer_scope = ScopeGraph(
            self.evidence_graph.graph_id,
            IRVersion("fact-ir-v1", "scope-extractor-v2", "scope-rules-v2"),
            self.evidence_graph.source_span,
            self.evidence_graph.nodes,
            self.evidence_graph.edges,
        )
        result = self.compare(evidence_scope=newer_scope)
        self.assertEqual(result.decision, Decision.REVIEW_REQUIRED)
        self.assertEqual(result.reason_code, "V2.VERSION.INCOMPATIBLE")

    def test_scalar_expression_requires_one_quantity_child(self):
        with self.assertRaisesRegex(ValueError, "SCALAR requires exactly one Quantity child"):
            Expression(
                ExpressionKind.SCALAR,
                children=(),
                spans=self.evidence.expression.spans,
            )

    def test_event_actor_and_action_provenance_must_be_authorized(self):
        claim_actor = Term("actor", TermStatus.KNOWN, "A사", "entity:A", (span("claim-event", 11, 12),))
        claim_action = Term("action", TermStatus.KNOWN, "투자", "action:invest", (span("claim-event", 13, 14),))
        evidence_actor = Term("actor", TermStatus.KNOWN, "A사", "entity:A", (span("evidence", 11, 12, "q-bad"),))
        evidence_action = Term("action", TermStatus.KNOWN, "투자", "action:invest", (span("evidence-event", 13, 14, "q-1"),))
        claim_event = Event(
            "event:claim", claim_actor, claim_action, "planned", "pending", "affirmative",
            spans=(span("claim-event", 11, 19),),
        )
        evidence_event = Event(
            "event:evidence", evidence_actor, evidence_action, "planned", "pending", "affirmative",
            spans=(span("evidence-event", 11, 19, "q-1"),),
        )
        claim = replace(self.claim, event_id="event:claim")
        evidence = replace(self.evidence, event_id="event:evidence")
        result = self.compare(
            claim=claim, evidence=evidence,
            claim_events={"event:claim": claim_event},
            evidence_events={"event:evidence": evidence_event},
        )
        self.assertEqual(result.decision, Decision.INVALID_STRUCTURE)
        self.assertEqual(result.reason_code, "V2.AUTHORITY.PROVENANCE_MISSING_OR_UNAUTHORIZED")

        missing_actor = replace(evidence_actor, spans=())
        missing_event = replace(evidence_event, actor=missing_actor)
        missing_result = self.compare(
            claim=claim, evidence=evidence,
            claim_events={"event:claim": claim_event},
            evidence_events={"event:evidence": missing_event},
        )
        self.assertEqual(missing_result.decision, Decision.INVALID_STRUCTURE)
        self.assertEqual(missing_result.reason_code, "V2.AUTHORITY.PROVENANCE_MISSING_OR_UNAUTHORIZED")

    def test_exact_fact_with_authorized_quote_and_matching_empty_scope_is_supported(self):
        result = self.compare()
        self.assertEqual(result.decision, Decision.SUPPORTED)
        self.assertEqual(result.reason_code, "V2.FACT.EXACT_MATCH")

    def test_evidence_fact_must_fit_inside_exact_authorized_quote_span(self):
        narrow_field = FieldRef(
            "card-1", "0.6", "fact", ("q-1",), "authority-v1",
            allowed_quote_spans=(span("evidence", 0, 15, "q-1"),),
        )
        result = compare_facts(
            self.claim, self.evidence,
            claim_scope=self.claim_graph, evidence_scope=self.evidence_graph,
            field_ref=narrow_field,
        )
        self.assertEqual(result.decision, Decision.INVALID_STRUCTURE)
        self.assertEqual(result.reason_code, "V2.AUTHORITY.PROVENANCE_MISSING_OR_UNAUTHORIZED")
        self.assertIn("span_outside_authorized_quote:fact", result.missing)

    def test_quote_outside_field_allowlist_is_invalid_structure(self):
        evidence, graph = make_fact("evidence-2", "evidence-2", quote_id="q-unauthorized")
        result = self.compare(evidence=evidence, evidence_scope=graph)
        self.assertEqual(result.decision, Decision.INVALID_STRUCTURE)
        self.assertEqual(result.reason_code, "V2.AUTHORITY.PROVENANCE_MISSING_OR_UNAUTHORIZED")

    def test_dropped_tax_or_approval_scope_is_unsupported(self):
        evidence_graph = add_bound_modifier(self.evidence_graph, "evidence-1")
        result = self.compare(evidence_scope=evidence_graph)
        self.assertEqual(result.decision, Decision.UNSUPPORTED)
        self.assertEqual(result.reason_code, "V2.SCOPE.MISMATCH")

    def test_unlisted_modifier_quote_cannot_authorize_a_scope_edge(self):
        fact_node = self.evidence_graph.nodes[0]
        modifier_span = span("evidence", 16, 19, "q-unauthorized")
        modifier = ScopeNode(
            "m:unauthorized", ScopeNodeKind.MODIFIER, "부가세 별도",
            (modifier_span,), modifier_kind=ModifierKind.TAX_BASIS,
            resolution=ScopeResolution.RESOLVED, canonical_value="tax:excluded",
        )
        with self.assertRaisesRegex(ValueError, "scope provenance"):
            ScopeGraph(
                "graph:evidence-1", VERSION, self.evidence_graph.source_span,
                (fact_node, modifier),
                (ScopeEdge("m:unauthorized", fact_node.node_id, ScopeEdgeType.APPLIES_TO, (modifier_span,)),),
            )

    def test_unresolved_modifier_blocks_supported_decision(self):
        source = span("evidence", 0, 100, "q-1")
        fact_node = self.evidence_graph.nodes[0]
        unresolved = ScopeNode(
            "m:unknown", ScopeNodeKind.MODIFIER, "추가 조건 미확인",
            (span("evidence", 16, 19, "q-1"),),
            modifier_kind=ModifierKind.OTHER,
            resolution=ScopeResolution.UNRESOLVED,
        )
        graph = ScopeGraph(
            "graph:evidence-1", VERSION, source,
            (fact_node, unresolved), (),
        )
        result = self.compare(evidence_scope=graph)
        self.assertEqual(result.decision, Decision.REVIEW_REQUIRED)
        self.assertEqual(result.reason_code, "V2.SCOPE.UNRESOLVED")

    def test_scope_fact_anchor_must_match_fact_source_spans(self):
        bad_anchor = ScopeNode(
            node_id="fact:claim-1",
            node_kind=ScopeNodeKind.FACT,
            raw_text="",
            spans=(span("claim", 30, 40),),
            fact_id="claim-1",
        )
        bad_graph = ScopeGraph(
            "graph:claim-1", VERSION, span("claim"),
            (bad_anchor,), (),
        )
        result = self.compare(claim_scope=bad_graph)
        self.assertEqual(result.decision, Decision.REVIEW_REQUIRED)
        self.assertEqual(result.reason_code, "V2.SCOPE.FACT_PROVENANCE_MISMATCH")

    def test_relation_actor_without_source_provenance_cannot_be_supported(self):
        relation_actor = Term("actor", TermStatus.KNOWN, "A사", "entity:A")
        relation = Relation(
            RelationType.OTHER, relation_actor, None, "attribution",
            "affirmative", TermStatus.KNOWN, self.evidence.spans,
        )
        evidence = replace(self.evidence, relations=(relation,))
        result = self.compare(evidence=evidence)
        self.assertEqual(result.decision, Decision.INVALID_STRUCTURE)
        self.assertEqual(result.reason_code, "V2.AUTHORITY.PROVENANCE_MISSING_OR_UNAUTHORIZED")

    def test_fact_descendant_spans_must_be_contained_by_fact_source_span(self):
        bad_entity_span = span("evidence", 50, 55, "q-1")
        bad_entity = replace(self.evidence.entity, spans=(bad_entity_span,))
        evidence = replace(self.evidence, entity=bad_entity)
        result = self.compare(evidence=evidence)
        self.assertEqual(result.decision, Decision.INVALID_STRUCTURE)
        self.assertEqual(result.reason_code, "V2.AUTHORITY.PROVENANCE_MISSING_OR_UNAUTHORIZED")
        self.assertIn("span_outside_fact:entity", result.missing)

    def test_unresolved_expression_nodes_cannot_become_supported(self):
        partial = Expression(
            ExpressionKind.PERCENT_OF,
            children=(self.evidence.expression.children[0],),
            spans=self.evidence.expression.spans,
            unresolved=("base_quantity_not_stated",),
        )
        evidence = replace(self.evidence, expression=partial)
        result = self.compare(evidence=evidence)
        self.assertEqual(result.decision, Decision.REVIEW_REQUIRED)
        self.assertEqual(result.reason_code, "V2.EVIDENCE.EXPRESSION_UNRESOLVED")

        unparsed = Expression(
            ExpressionKind.UNPARSED, children=(), spans=self.evidence.expression.spans,
            unresolved=("quantity_unparsed",),
        )
        evidence = replace(self.evidence, expression=unparsed)
        result = self.compare(evidence=evidence)
        self.assertEqual(result.decision, Decision.REVIEW_REQUIRED)
        self.assertEqual(result.reason_code, "V2.EVIDENCE.EXPRESSION_UNRESOLVED")

    def test_equivalent_decimal_spellings_are_not_a_contradiction(self):
        evidence, graph = make_fact(
            "evidence-decimal", "evidence-decimal", quote_id="q-1", value="300000000.0",
        )
        result = self.compare(evidence=evidence, evidence_scope=graph)
        self.assertEqual(result.decision, Decision.SUPPORTED)
        self.assertEqual(result.reason_code, "V2.FACT.EXACT_MATCH")

    def test_scope_mismatch_is_checked_before_numeric_contradiction(self):
        evidence, graph = make_fact(
            "evidence-scope-value", "evidence-scope-value",
            quote_id="q-1", value="400000000",
        )
        graph = add_bound_modifier(graph, "evidence-scope-value")
        result = self.compare(evidence=evidence, evidence_scope=graph)
        self.assertEqual(result.decision, Decision.UNSUPPORTED)
        self.assertEqual(result.reason_code, "V2.SCOPE.MISMATCH")

    def test_transition_direction_is_part_of_the_comparable_fact(self):
        from validation_scripts.semantic_v2.quantity_parser import parse_quantity_expression

        claim_text = "3억원→4억원 증가"
        evidence_text = "3억원→4억원 감소"
        claim_source = span("claim", 10, 10 + len(claim_text))
        evidence_source = span("evidence", 10, 10 + len(evidence_text), "q-1")
        claim_parse = parse_quantity_expression(claim_text, source_span=claim_source)
        evidence_parse = parse_quantity_expression(evidence_text, source_span=evidence_source, )
        self.assertEqual(claim_parse.status.value, "PARSED")
        self.assertEqual(evidence_parse.status.value, "PARSED")
        claim = replace(self.claim, expression=claim_parse.expression, spans=(claim_source,))
        evidence = replace(self.evidence, expression=evidence_parse.expression, spans=(evidence_source,))
        claim_anchor = replace(self.claim_graph.nodes[0], spans=(claim_source,))
        evidence_anchor = replace(self.evidence_graph.nodes[0], spans=(evidence_source,))
        claim_graph = replace(self.claim_graph, nodes=(claim_anchor,))
        evidence_graph = replace(self.evidence_graph, nodes=(evidence_anchor,))
        result = self.compare(
            claim=claim, evidence=evidence,
            claim_scope=claim_graph, evidence_scope=evidence_graph,
        )
        self.assertEqual(result.decision, Decision.CONTRADICTION)
        self.assertEqual(result.reason_code, "V2.TRANSITION.DIRECTION_CONTRADICTION")

    def test_scalar_value_mismatch_is_a_contradiction_only_with_matching_dimensions(self):
        evidence, graph = make_fact("evidence-2", "evidence-2", quote_id="q-1", value="400000000")
        result = self.compare(evidence=evidence, evidence_scope=graph)
        self.assertEqual(result.decision, Decision.CONTRADICTION)
        self.assertEqual(result.reason_code, "V2.EXPRESSION.VALUE_CONTRADICTION")

    def test_metric_mismatch_is_not_treated_as_a_numeric_contradiction(self):
        evidence, graph = make_fact("evidence-2", "evidence-2", quote_id="q-1", metric="metric:revenue")
        result = self.compare(evidence=evidence, evidence_scope=graph)
        self.assertEqual(result.decision, Decision.UNSUPPORTED)
        self.assertEqual(result.reason_code, "V2.IDENTITY.MISMATCH")

    def test_period_mismatch_is_unsupported_not_a_value_contradiction(self):
        claim_period = Period("gregorian", None, "2024-01-01", "2025-01-01", "year", "actual", (span("claim-p", 16, 19),))
        evidence_period = Period("gregorian", None, "2025-01-01", "2026-01-01", "year", "actual", (span("evidence-p", 16, 19, "q-1"),))
        claim, claim_graph = make_fact("claim-p", "claim-p")
        evidence, evidence_graph = make_fact("evidence-p", "evidence-p", quote_id="q-1")
        claim = Fact(claim.fact_id, claim.entity, claim.metric, claim_period, claim.expression, None, (), claim.spans)
        evidence = Fact(evidence.fact_id, evidence.entity, evidence.metric, evidence_period, evidence.expression, None, (), evidence.spans)
        result = self.compare(claim=claim, evidence=evidence, claim_scope=claim_graph, evidence_scope=evidence_graph)
        self.assertEqual(result.decision, Decision.UNSUPPORTED)
        self.assertEqual(result.reason_code, "V2.PERIOD.MISMATCH")

    def test_relation_target_event_must_resolve_before_comparison(self):
        claim_actor = Term("actor", TermStatus.KNOWN, "A사", "entity:A", (span("claim", 11, 12),))
        claim_action = Term("action", TermStatus.KNOWN, "투자", "action:invest", (span("claim", 13, 14),))
        evidence_actor = Term("actor", TermStatus.KNOWN, "A사", "entity:A", (span("evidence", 11, 12, "q-1"),))
        evidence_action = Term("action", TermStatus.KNOWN, "투자", "action:invest", (span("evidence", 13, 14, "q-1"),))
        claim_event = Event("event:claim", claim_actor, claim_action, "planned", "pending", "affirmative", spans=(span("claim", 11, 19),))
        evidence_event = Event("event:evidence", evidence_actor, evidence_action, "planned", "pending", "affirmative", spans=(span("evidence", 11, 19, "q-1"),))
        claim_relation = Relation(
            RelationType.CONDITION, claim_actor, "event:claim", "approval pending",
            "affirmative", TermStatus.KNOWN, (span("claim", 15, 18),),
        )
        evidence_relation = Relation(
            RelationType.CONDITION, evidence_actor, "event:evidence", "approval pending",
            "affirmative", TermStatus.KNOWN, (span("evidence", 15, 18, "q-1"),),
        )
        claim = Fact(
            self.claim.fact_id, self.claim.entity, self.claim.metric, None,
            self.claim.expression, None, (claim_relation,), self.claim.spans,
        )
        evidence = Fact(
            self.evidence.fact_id, self.evidence.entity, self.evidence.metric, None,
            self.evidence.expression, None, (evidence_relation,), self.evidence.spans,
        )
        unresolved = self.compare(claim=claim, evidence=evidence)
        self.assertEqual(unresolved.decision, Decision.REVIEW_REQUIRED)
        matched = self.compare(
            claim=claim, evidence=evidence,
            claim_events={"event:claim": claim_event},
            evidence_events={"event:evidence": evidence_event},
        )
        self.assertEqual(matched.decision, Decision.SUPPORTED)

    def test_planned_vs_completed_event_state_is_a_contradiction(self):
        claim_action = Term("action", TermStatus.KNOWN, "투자", "action:invest", (span("claim-event", 13, 14),))
        claim_actor = Term("actor", TermStatus.KNOWN, "A사", "entity:A", (span("claim-event", 11, 12),))
        evidence_action = Term("action", TermStatus.KNOWN, "투자", "action:invest", (span("evidence-event", 13, 14, "q-1"),))
        evidence_actor = Term("actor", TermStatus.KNOWN, "A사", "entity:A", (span("evidence-event", 11, 12, "q-1"),))
        planned = Event("event:claim", claim_actor, claim_action, "planned", "pending", "affirmative", spans=(span("claim-event", 11, 19),))
        completed = Event("event:evidence", evidence_actor, evidence_action, "completed", "complete", "affirmative", spans=(span("evidence-event", 11, 19, "q-1"),))
        claim, claim_graph = make_fact("claim-event", "claim-event", event_id="event:claim")
        evidence, evidence_graph = make_fact("evidence-event", "evidence-event", quote_id="q-1", event_id="event:evidence")
        result = self.compare(
            claim=claim, evidence=evidence,
            claim_scope=claim_graph, evidence_scope=evidence_graph,
            claim_events={"event:claim": planned},
            evidence_events={"event:evidence": completed},
        )
        self.assertEqual(result.decision, Decision.CONTRADICTION)
        self.assertEqual(result.reason_code, "V2.EVENT.STATE_CONTRADICTION")

        scoped_evidence = add_bound_modifier(evidence_graph, "evidence-event")
        scoped_result = self.compare(
            claim=claim, evidence=evidence,
            claim_scope=claim_graph, evidence_scope=scoped_evidence,
            claim_events={"event:claim": planned},
            evidence_events={"event:evidence": completed},
        )
        self.assertEqual(scoped_result.decision, Decision.UNSUPPORTED)
        self.assertEqual(scoped_result.reason_code, "V2.SCOPE.MISMATCH")


if __name__ == "__main__":
    unittest.main()
