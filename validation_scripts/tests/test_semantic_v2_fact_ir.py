"""Contracts for the immutable V2 semantic intermediate representation."""
import json
import unittest
from dataclasses import FrozenInstanceError

from validation_scripts.semantic_v2.models import (
    Decision,
    Event,
    Expression,
    ExpressionKind,
    Fact,
    FieldRef,
    Finding,
    IRVersion,
    Period,
    Quantity,
    Relation,
    RelationType,
    SourceSpan,
    Term,
    TermStatus,
    Transition,
    to_primitive,
)


SHA = "a" * 64


def span(start=0, end=4, quote_id=None, cell_id=None):
    return SourceSpan(
        source_id="source-1",
        version_id="version-1",
        source_sha256=SHA,
        start=start,
        end=end,
        language="ko",
        block_id="b000001",
        quote_id=quote_id,
        cell_id=cell_id,
    )


class FactIRTests(unittest.TestCase):
    def test_ir_versions_are_pinned_and_immutable(self):
        version = IRVersion("fact-ir-v1", "extractor-v1", "rules-v1")
        self.assertEqual(version.schema_version, "fact-ir-v1")
        with self.assertRaises(FrozenInstanceError):
            version.rule_version = "rules-v2"

    def test_field_ref_requires_quote_spans_to_use_authorized_quote_ids(self):
        authorized = FieldRef(
            "card-1", "0.6", "fact", ("q-1",), "authority-v1",
            allowed_quote_spans=(span(0, 10, quote_id="q-1"),),
        )
        self.assertEqual(authorized.allowed_quote_spans[0].quote_id, "q-1")
        with self.assertRaisesRegex(ValueError, "authorized quote ID"):
            FieldRef(
                "card-1", "0.6", "fact", ("q-1",), "authority-v1",
                allowed_quote_spans=(span(0, 10, quote_id="q-2"),),
            )

    def test_entity_and_metric_are_distinct_typed_terms(self):
        entity = Term("entity", TermStatus.KNOWN, "A사", "entity:A", (span(),))
        metric = Term("metric", TermStatus.KNOWN, "투자액", "metric:investment", (span(5, 8),))
        self.assertNotEqual(entity.kind, metric.kind)
        self.assertNotEqual(entity.canonical_id, metric.canonical_id)
        with self.assertRaises(FrozenInstanceError):
            metric.raw = "지원액"

    def test_quantity_uses_exact_decimal_string_not_float(self):
        amount = Quantity("350000000.125", "KRW", "KRW", "won", "currency", (span(),))
        self.assertEqual(str(amount.decimal_string), "350000000.125")
        with self.assertRaises(ValueError):
            Quantity("3.5e8", "KRW", "KRW", None, "currency")
        with self.assertRaises(ValueError):
            Quantity("350000000.0x", "KRW", "KRW", None, "currency")

    def test_expression_preserves_order_and_rejects_invalid_binary_arity(self):
        left = Quantity("350000000", "KRW", "KRW", None, "currency", (span(),))
        right = Quantity("2", None, None, None, "scalar", (span(5, 6),))
        expression = Expression(
            ExpressionKind.MULTIPLY,
            children=(left, right),
            operand_order=(0, 1),
            spans=(span(0, 6),),
        )
        self.assertEqual(expression.children[0], left)
        self.assertEqual(expression.operand_order, (0, 1))
        with self.assertRaises(ValueError):
            Expression(ExpressionKind.DIVIDE, children=(left,))
        with self.assertRaises(ValueError):
            Expression(ExpressionKind.ADD, children=(left, right), operand_order=(1, 1))
        with self.assertRaises(ValueError):
            Expression(ExpressionKind.ADD, children=(left, right))

    def test_unparsed_expression_must_retain_why_it_was_not_parsed(self):
        with self.assertRaises(ValueError):
            Expression(ExpressionKind.UNPARSED)
        unresolved = Expression(ExpressionKind.UNPARSED, unresolved=("unknown_operator",), spans=(span(),))
        self.assertEqual(unresolved.unresolved, ("unknown_operator",))

    def test_period_requires_a_valid_half_open_interval(self):
        period = Period("gregorian", None, "2024-01-01", "2025-01-01", "year", "reporting", (span(),))
        self.assertEqual(period.start, "2024-01-01")
        with self.assertRaises(ValueError):
            Period("gregorian", None, "2024-01-01", "2024-01-01", "year", "reporting")
        with self.assertRaises(ValueError):
            Period("fiscal", "13-01", None, None, "fiscal_year", "reporting")

    def test_fact_keeps_entity_metric_period_expression_and_relations_separate(self):
        entity = Term("entity", TermStatus.KNOWN, "A사", "entity:A", (span(),))
        metric = Term("metric", TermStatus.KNOWN, "투자액", "metric:investment", (span(5, 8),))
        amount = Quantity("300000000", "KRW", "KRW", None, "currency", (span(9, 13),))
        expression = Expression(ExpressionKind.SCALAR, children=(amount,), spans=(span(9, 13),))
        action = Term("action", TermStatus.KNOWN, "투자", "action:invest", (span(14, 16),))
        event = Event("event-1", entity, action, "completed", "complete", "affirmative", spans=(span(),))
        condition = Relation(
            RelationType.PREREQUISITE, None, "event-1", "board approval",
            "affirmative", TermStatus.KNOWN, (span(),),
        )
        fact = Fact(
            "fact-1", entity, metric,
            Period("gregorian", None, "2024-01-01", "2025-01-01", "year", "reporting"),
            expression, event.event_id, (condition,), (span(),),
        )
        self.assertEqual(fact.entity.canonical_id, "entity:A")
        self.assertEqual(fact.metric.canonical_id, "metric:investment")
        self.assertEqual(fact.event_id, event.event_id)
        self.assertEqual(fact.relations[0].target_event_id, event.event_id)
        with self.assertRaises(ValueError):
            Relation(RelationType.CONDITION, None, None, "approval", "affirmative", TermStatus.KNOWN, (span(),))

    def test_transition_preserves_both_endpoints_and_direction(self):
        before = Quantity("300000000", "KRW", "KRW", None, "currency", (span(),))
        after = Quantity("400000000", "KRW", "KRW", None, "currency", (span(5, 9),))
        transition = Transition(before, after, None, "increase", (span(),))
        event = Event(
            "event-2", None, Term("action", TermStatus.AMBIGUOUS, "변경"),
            "completed", "complete", "affirmative", transition=transition,
        )
        self.assertEqual(event.transition.before.decimal_string, "300000000")
        self.assertEqual(event.transition.after.decimal_string, "400000000")

    def test_field_authority_is_explicit_and_unique(self):
        field = FieldRef("card-1", "0.6", "fact", ("quote-1", "quote-2"), "authority-v1")
        self.assertEqual(field.allowed_quote_ids, ("quote-1", "quote-2"))
        with self.assertRaises(ValueError):
            FieldRef("card-1", "0.6", "fact", ("quote-1", "quote-1"), "authority-v1")

    def test_supported_finding_requires_evidence_spans(self):
        with self.assertRaises(ValueError):
            Finding("claim-1", "fact", Decision.SUPPORTED, "MATCH", (span(),), (), (), "rule-v1")
        with self.assertRaises(ValueError):
            Finding("claim-1", "fact", Decision.SUPPORTED, "MATCH", (span(),), (span(5, 9),), (), "rule-v1")
        finding = Finding(
            "claim-1", "fact", Decision.SUPPORTED, "MATCH",
            (span(),), (span(5, 9, quote_id="quote-1"),), (), "rule-v1",
        )
        payload = to_primitive(finding)
        self.assertEqual(payload["decision"], "SUPPORTED")
        self.assertEqual(payload["evidence_spans"][0]["quote_id"], "quote-1")
        json.dumps(payload, ensure_ascii=False)

    def test_source_span_is_versioned_and_checks_decoded_bounds(self):
        item = span(2, 6)
        item.validate_against("가나다라마바사")
        with self.assertRaises(ValueError):
            item.validate_against("가나")
        with self.assertRaises(ValueError):
            SourceSpan("s", "v", "bad-hash", 0, 1, "ko", "b1")
        with self.assertRaises(ValueError):
            SourceSpan("s", "v", SHA, 4, 4, "ko", "b1")


if __name__ == "__main__":
    unittest.main()
