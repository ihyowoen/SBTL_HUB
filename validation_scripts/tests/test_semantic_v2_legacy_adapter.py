"""Fail-closed bridge tests from legacy claim facts to V2 Fact IR."""

import unittest
from dataclasses import replace

from validation_scripts.semantic_v2.legacy_adapter import (
    AdaptationStatus,
    LegacyFactView,
    LegacySourceContext,
    adapt_legacy_fact,
)
from validation_scripts.semantic_v2.models import (
    ModifierKind,
    Relation,
    RelationType,
    ScopeEdge,
    ScopeEdgeType,
    ScopeNode,
    ScopeNodeKind,
    ScopeResolution,
    SourceSpan,
    Term,
    TermStatus,
)


SHA = "c" * 64


def make_source(sentence, *, start=7, quote_id="q-legacy", quote_span=None):
    decoded = "prefix " + sentence + " suffix"
    authorized = quote_span or SourceSpan(
        "legacy-source", "v1", SHA, start, start + len(sentence),
        "ko", "b000001", quote_id,
    )
    return LegacySourceContext(
        source_id="legacy-source",
        version_id="v1",
        source_sha256=SHA,
        language="ko",
        block_id="b000001",
        quote_id=quote_id,
        decoded_text=decoded,
        sentence_start=start,
        quote_span=authorized,
    )


def make_entity(source, sentence):
    begin = sentence.index("A사")
    span = SourceSpan(
        source.source_id, source.version_id, source.source_sha256,
        source.sentence_start + begin, source.sentence_start + begin + 2,
        source.language, source.block_id, source.quote_id,
    )
    return Term("entity", TermStatus.KNOWN, "A사", "entity:A", (span,))


def make_legacy(sentence, quantity_text="3억원", **kwargs):
    start = sentence.index(quantity_text)
    return LegacyFactView(
        sentence=sentence,
        start=start,
        end=start + len(quantity_text),
        label="투자액",
        **kwargs,
    )


class LegacyAdapterTests(unittest.TestCase):
    def test_exact_source_mapping_adapts_simple_numeric_fact(self):
        sentence = "A사는 투자액 3억원이다."
        source = make_source(sentence)
        result = adapt_legacy_fact(
            make_legacy(sentence),
            fact_id="fact-1",
            source=source,
            entity=make_entity(source, sentence),
        )
        self.assertEqual(result.status, AdaptationStatus.ADAPTED)
        self.assertIsNotNone(result.fact)
        self.assertIsNotNone(result.scope_graph)
        self.assertEqual(result.fact.expression.kind.value, "SCALAR")
        self.assertEqual(result.fact.unresolved, ())
        self.assertTrue(result.scope_graph.complete)
        self.assertEqual(result.fact.spans[0].quote_id, "q-legacy")

    def test_normalized_text_without_exact_source_mapping_is_not_adapted(self):
        sentence = "A사는 투자액 3억원이다."
        source = make_source("A사는  투자액 3억원이다.")
        result = adapt_legacy_fact(
            make_legacy(sentence),
            fact_id="fact-2",
            source=source,
            entity=make_entity(source, sentence),
        )
        self.assertEqual(result.status, AdaptationStatus.UNMAPPED)
        self.assertIsNone(result.fact)
        self.assertIn("source_mapping_mismatch", result.unresolved)

    def test_missing_authorized_quote_span_is_unmapped(self):
        sentence = "A사는 투자액 3억원이다."
        source = replace(make_source(sentence), quote_span=None)
        result = adapt_legacy_fact(
            make_legacy(sentence), fact_id="fact-no-quote",
            source=source, entity=make_entity(source, sentence),
        )
        self.assertEqual(result.status, AdaptationStatus.UNMAPPED)
        self.assertIn("authorized_quote_span_missing", result.unresolved)

    def test_sentence_outside_authorized_quote_span_is_unmapped(self):
        sentence = "A사는 투자액 3억원이다."
        source = make_source(sentence)
        narrow_quote = SourceSpan(
            source.source_id, source.version_id, source.source_sha256,
            source.sentence_start, source.sentence_start + 4,
            source.language, source.block_id, source.quote_id,
        )
        bad_source = LegacySourceContext(
            source_id=source.source_id,
            version_id=source.version_id,
            source_sha256=source.source_sha256,
            language=source.language,
            block_id=source.block_id,
            quote_id=source.quote_id,
            decoded_text=source.decoded_text,
            sentence_start=source.sentence_start,
            quote_span=narrow_quote,
        )
        result = adapt_legacy_fact(
            make_legacy(sentence), fact_id="fact-quote", source=bad_source,
            entity=make_entity(bad_source, sentence),
        )
        self.assertEqual(result.status, AdaptationStatus.UNMAPPED)
        self.assertIn("sentence_outside_authorized_quote", result.unresolved)

    def test_caller_supplied_term_span_must_match_authorized_quote_id(self):
        sentence = "A사는 투자액 3억원이다."
        source = make_source(sentence)
        original = make_entity(source, sentence)
        bad_span = SourceSpan(
            source.source_id, source.version_id, source.source_sha256,
            original.spans[0].start, original.spans[0].end,
            source.language, source.block_id, "q-unauthorized",
        )
        bad_entity = Term("entity", TermStatus.KNOWN, "A사", "entity:A", (bad_span,))
        result = adapt_legacy_fact(
            make_legacy(sentence), fact_id="fact-bad-quote",
            source=source, entity=bad_entity,
        )
        self.assertEqual(result.status, AdaptationStatus.UNRESOLVED)
        self.assertIn("entity_source_span_invalid", result.unresolved)

    def test_relation_target_event_must_have_a_bound_event_definition(self):
        sentence = "A사는 투자액 3억원이다."
        source = make_source(sentence)
        relation_span = SourceSpan(
            source.source_id, source.version_id, source.source_sha256,
            source.sentence_start + 3, source.sentence_start + 6,
            source.language, source.block_id, source.quote_id,
        )
        relation = Relation(
            RelationType.CONDITION, None, "event:missing",
            "approval pending", "affirmative", TermStatus.KNOWN,
            (relation_span,),
        )
        result = adapt_legacy_fact(
            make_legacy(sentence, conditions=("이사회 승인 필요",)),
            fact_id="fact-relation-event", source=source,
            entity=make_entity(source, sentence), relations=(relation,),
            covered_legacy_fields=("conditions",),
        )
        self.assertEqual(result.status, AdaptationStatus.UNRESOLVED)
        self.assertIn("relation_event_definition_not_bound:event:missing", result.unresolved)

    def test_unmapped_legacy_scope_becomes_explicit_unresolved_modifier(self):
        sentence = "A사는 투자액 3억원(세전)이다."
        source = make_source(sentence)
        legacy = make_legacy(sentence, scope=("세전",))
        result = adapt_legacy_fact(
            legacy,
            fact_id="fact-3",
            source=source,
            entity=make_entity(source, sentence),
        )
        self.assertEqual(result.status, AdaptationStatus.UNRESOLVED)
        self.assertIn("legacy_scope_not_mapped", result.unresolved)
        self.assertFalse(result.scope_graph.complete)
        unresolved = [
            node for node in result.scope_graph.nodes
            if node.node_kind is ScopeNodeKind.MODIFIER
        ]
        self.assertEqual(len(unresolved), 1)
        self.assertEqual(unresolved[0].resolution, ScopeResolution.UNRESOLVED)

    def test_explicit_source_located_scope_mapping_can_complete_graph(self):
        sentence = "A사는 투자액 3억원(세전)이다."
        source = make_source(sentence)
        legacy = make_legacy(sentence, scope=("세전",))
        start = sentence.index("세전")
        modifier_span = SourceSpan(
            source.source_id, source.version_id, source.source_sha256,
            source.sentence_start + start, source.sentence_start + start + 2,
            source.language, source.block_id, source.quote_id,
        )
        modifier = ScopeNode(
            "modifier:tax", ScopeNodeKind.MODIFIER, "세전", (modifier_span,),
            modifier_kind=ModifierKind.TAX_BASIS,
            resolution=ScopeResolution.RESOLVED,
            canonical_value="tax:gross",
        )
        result = adapt_legacy_fact(
            legacy,
            fact_id="fact-4",
            source=source,
            entity=make_entity(source, sentence),
            scope_modifiers=(modifier,),
            scope_edges=(
                ScopeEdge("modifier:tax", "fact:fact-4", ScopeEdgeType.APPLIES_TO, (modifier_span,)),
            ),
            covered_legacy_fields=("scope",),
        )
        self.assertEqual(result.status, AdaptationStatus.ADAPTED)
        self.assertTrue(result.scope_graph.complete)
        self.assertEqual(len(result.scope_graph.edges), 1)

    def test_unmapped_conditions_cannot_be_silently_dropped(self):
        sentence = "A사는 투자액 3억원이다."
        source = make_source(sentence)
        legacy = make_legacy(sentence, conditions=("이사회 승인 필요",))
        result = adapt_legacy_fact(
            legacy,
            fact_id="fact-5",
            source=source,
            entity=make_entity(source, sentence),
        )
        self.assertEqual(result.status, AdaptationStatus.UNRESOLVED)
        self.assertIn("legacy_relations_not_mapped", result.unresolved)
        self.assertFalse(result.scope_graph.complete)

    def test_unsupported_quantity_is_preserved_as_unresolved(self):
        sentence = "A사는 투자액 3억원foo이다."
        source = make_source(sentence)
        legacy = make_legacy(sentence, quantity_text="3억원foo")
        result = adapt_legacy_fact(
            legacy,
            fact_id="fact-6",
            source=source,
            entity=make_entity(source, sentence),
        )
        self.assertEqual(result.status, AdaptationStatus.UNRESOLVED)
        self.assertNotEqual(result.quantity_parse.status.value, "PARSED")
        self.assertEqual(result.fact.expression.kind.value, "UNPARSED")

    def test_missing_entity_or_metric_keeps_fact_unresolved(self):
        sentence = "투자액 3억원이다."
        source = make_source(sentence)
        start = sentence.index("3억원")
        legacy = LegacyFactView(
            sentence=sentence, start=start, end=start + len("3억원"), label="",
        )
        result = adapt_legacy_fact(
            legacy,
            fact_id="fact-7",
            source=source,
        )
        self.assertEqual(result.status, AdaptationStatus.UNRESOLVED)
        self.assertIn("entity_not_bound", result.unresolved)
        self.assertIn("metric_not_bound", result.unresolved)

    def test_event_reference_requires_a_source_located_event_definition(self):
        sentence = "A사는 투자액 3억원을 투자할 계획이다."
        source = make_source(sentence)
        legacy = make_legacy(sentence)
        result = adapt_legacy_fact(
            legacy,
            fact_id="fact-event",
            source=source,
            entity=make_entity(source, sentence),
            event_id="event:plan",
        )
        self.assertEqual(result.status, AdaptationStatus.UNRESOLVED)
        self.assertIn("event_definition_not_bound", result.unresolved)

    def test_legacy_fact_object_is_adapted_without_importing_legacy_module(self):
        class LegacyObject:
            sentence = "A사는 투자액 3억원이다."
            start = sentence.index("3억원")
            end = start + len("3억원")
            label = "투자액"
            periods = ()
            events = ()
            negative = ()
            conditions = ()
            roles = ()
            operands = ()
            peers = ()
            qualifiers = ()
            recurrence = ()
            scope = ()
            unresolved = ()

        source = make_source(LegacyObject.sentence)
        result = adapt_legacy_fact(
            LegacyObject(),
            fact_id="fact-8",
            source=source,
            entity=make_entity(source, LegacyObject.sentence),
        )
        self.assertEqual(result.status, AdaptationStatus.ADAPTED)


if __name__ == "__main__":
    unittest.main()
