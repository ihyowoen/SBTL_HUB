"""Adversarial closure checks: equality must not certify unresolved meaning."""
from dataclasses import replace
import unittest

from validation_scripts.semantic_v2.comparison import compare_facts
from validation_scripts.semantic_v2.legacy_adapter import AdaptationStatus, adapt_legacy_fact
from validation_scripts.semantic_v2.models import (
    Decision, Event, Expression, ExpressionKind, FieldRef, Period, Relation,
    RelationType, Term, TermStatus, Transition,
)
from validation_scripts.semantic_v2.quantity_parser import parse_quantity_expression
from validation_scripts.tests.test_semantic_v2_scope_graph import make_fact, span
from validation_scripts.tests.test_semantic_v2_legacy_adapter import make_source, make_entity, make_legacy


class ResolutionClosureTests(unittest.TestCase):
    def setUp(self):
        self.claim, self.cg = make_fact("claim", "claim")
        self.evidence, self.eg = make_fact("evidence", "evidence", quote_id="q-1")
        self.field = FieldRef("card", "0.6", "fact", ("q-1",), "authority",
                              allowed_quote_spans=(self.eg.source_span,))

    def compare(self, claim=None, evidence=None, **kwargs):
        return compare_facts(claim or self.claim, evidence or self.evidence,
                             claim_scope=self.cg, evidence_scope=self.eg,
                             field_ref=self.field, **kwargs)

    def expr(self, text, fact):
        loc = fact.spans[0]
        return parse_quantity_expression(
            text, source_span=replace(loc, end=loc.start + len(text))
        ).expression

    def event(self, fact, **kwargs):
        loc = fact.spans[0]
        return Event("evt-" + fact.fact_id, fact.entity,
                     Term("action", TermStatus.KNOWN, "투자", "action:invest", (loc,)),
                     "planned", "pending", "affirmative", spans=(loc,), **kwargs)

    def compare_events(self, claim_event, evidence_event, *, relation=False):
        def bind(fact, event):
            if relation:
                return replace(fact, relations=(Relation(
                    RelationType.CONDITION, None, event.event_id, "approval",
                    "affirmative", TermStatus.KNOWN, fact.spans,
                ),))
            return replace(fact, event_id=event.event_id)
        return self.compare(bind(self.claim, claim_event), bind(self.evidence, evidence_event),
                            claim_events={claim_event.event_id: claim_event},
                            evidence_events={evidence_event.event_id: evidence_event})

    def period(self, fact, *, resolved=False):
        return Period("gregorian", None, "2024-01-01" if resolved else None,
                      "2025-01-01" if resolved else None, "year", "reporting", fact.spans)

    def transition(self, fact, endpoint=None, text=None):
        values = dict(before=fact.expression, after=fact.expression, delta=fact.expression)
        if endpoint:
            values[endpoint] = self.expr(text, fact)
        return Transition(**values, direction="increase", spans=fact.spans)

    def test_unresolved_event_transition_endpoints_never_certify(self):
        for relation in (False, True):
            for endpoint in ("before", "after", "delta"):
                for text in ("매출의17%", "x"):
                    for side in ("claim", "evidence", "both"):
                        with self.subTest(relation=relation, endpoint=endpoint, text=text, side=side):
                            left = self.event(self.claim, transition=self.transition(
                                self.claim, endpoint if side != "evidence" else None, text))
                            right = self.event(self.evidence, transition=self.transition(
                                self.evidence, endpoint if side != "claim" else None, text))
                            self.assertEqual(self.compare_events(left, right, relation=relation).decision,
                                             Decision.REVIEW_REQUIRED)

    def test_resolved_event_transition_still_matches_on_both_paths(self):
        for relation in (False, True):
            with self.subTest(relation=relation):
                left = self.event(self.claim, transition=self.transition(self.claim))
                right = self.event(self.evidence, transition=self.transition(self.evidence))
                self.assertEqual(self.compare_events(left, right, relation=relation).decision, Decision.SUPPORTED)

    def test_present_unresolved_periods_are_not_equal_at_any_depth(self):
        for left_resolved, right_resolved in ((False, False), (False, True), (True, False), (True, True)):
            with self.subTest(left=left_resolved, right=right_resolved):
                lp, rp = self.period(self.claim, resolved=left_resolved), self.period(self.evidence, resolved=right_resolved)
                expected = Decision.SUPPORTED if left_resolved and right_resolved else Decision.REVIEW_REQUIRED
                self.assertEqual(self.compare(replace(self.claim, period=lp), replace(self.evidence, period=rp)).decision, expected)
                for relation in (False, True):
                    self.assertEqual(self.compare_events(self.event(self.claim, periods=(lp,)),
                                                        self.event(self.evidence, periods=(rp,)), relation=relation).decision, expected)

    def test_percent_of_arity_and_explicit_partial_contract(self):
        quantity = self.claim.expression.children[0]
        for children, order, unresolved in (((), (), ()), ((), (), ("missing",)),
                                            ((quantity,), (), ()), ((quantity, quantity), (), ()),
                                            ((quantity, quantity), (1, 0), ())):
            with self.subTest(children=len(children), order=order, unresolved=unresolved):
                with self.assertRaises(ValueError):
                    Expression(ExpressionKind.PERCENT_OF, children=children, operand_order=order,
                               unresolved=unresolved, spans=self.claim.spans)
        partial = self.expr("매출의17%", self.claim)
        self.assertTrue(partial.unresolved)
        self.assertEqual(len(partial.children), 1)

    def test_percent_of_ratio_type_cannot_be_bypassed_by_manual_ir(self):
        for unit, dimension in (("%p", "percentage_point"), ("KRW", "currency"), (None, "scalar")):
            def bad(fact):
                q = fact.expression.children[0]
                wrong = replace(q, unit=unit, dimension=dimension, currency=None)
                x = Expression(ExpressionKind.PERCENT_OF, (q, wrong), (0, 1), spans=fact.spans)
                return replace(fact, expression=x)
            with self.subTest(unit=unit, dimension=dimension):
                self.assertEqual(self.compare(bad(self.claim), bad(self.evidence)).decision, Decision.REVIEW_REQUIRED)

    def test_resolved_percent_of_and_plain_absent_period_preserve_support(self):
        # All source spans are inside the fixture's authorized Fact span.
        left = self.expr("3억원의17%", self.claim)
        right = self.expr("3억원의17%", self.evidence)
        self.assertFalse(left.unresolved)
        self.assertEqual(self.compare(replace(self.claim, expression=left),
                                      replace(self.evidence, expression=right)).decision, Decision.SUPPORTED)
        self.assertEqual(self.compare().decision, Decision.SUPPORTED)

    def test_unknown_event_state_cannot_certify_by_equality(self):
        for attr in ("state", "completion", "polarity"):
            for relation in (False, True):
                with self.subTest(attr=attr, relation=relation):
                    left = replace(self.event(self.claim), **{attr: "unknown"})
                    right = replace(self.event(self.evidence), **{attr: "unknown"})
                    self.assertEqual(self.compare_events(left, right, relation=relation).decision, Decision.REVIEW_REQUIRED)

    def test_event_mapping_key_cannot_substitute_another_event(self):
        left = self.event(self.claim)
        right = self.event(self.evidence)
        result = self.compare(replace(self.claim, event_id="wrong"), replace(self.evidence, event_id=right.event_id),
                              claim_events={"wrong": left}, evidence_events={right.event_id: right})
        self.assertEqual(result.decision, Decision.REVIEW_REQUIRED)

    def test_adapter_rejects_unresolved_period_and_event_period(self):
        for year in ("2024", "2025"):
            sentence = f"A사는 {year}년 투자액 3억원이다."
            source = make_source(sentence)
            loc = replace(source.quote_span, start=source.sentence_start + sentence.index(year),
                          end=source.sentence_start + sentence.index(year) + 5)
            period = Period("gregorian", None, None, None, "year", "reporting", (loc,))
            entity = make_entity(source, sentence)
            legacy = make_legacy(sentence, periods=(year,))
            with self.subTest(year=year):
                result = adapt_legacy_fact(legacy, fact_id=year, source=source, entity=entity,
                                           period=period, covered_legacy_fields=("periods",))
                self.assertEqual(result.status, AdaptationStatus.UNRESOLVED)
                self.assertIn("period.interval_unresolved", result.unresolved)
                resolved = replace(period, start=f"{year}-01-01", end_exclusive=f"{int(year)+1}-01-01")
                self.assertEqual(adapt_legacy_fact(legacy, fact_id=year, source=source, entity=entity,
                                  period=resolved, covered_legacy_fields=("periods",)).status,
                                 AdaptationStatus.ADAPTED)
                ev = Event("evt", entity, Term("action", TermStatus.KNOWN, "투자", "action:invest", (source.quote_span,)),
                           "planned", "pending", "affirmative", periods=(period,), spans=(source.quote_span,))
                result = adapt_legacy_fact(make_legacy(sentence), fact_id=year, source=source,
                                           entity=entity, event_id="evt", event_definition=ev)
                self.assertEqual(result.status, AdaptationStatus.UNRESOLVED)
                self.assertIn("event.period[0].interval_unresolved", result.unresolved)


if __name__ == "__main__":
    unittest.main()
