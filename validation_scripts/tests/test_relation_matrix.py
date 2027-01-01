"""Directed mutation controls. Truth labels are independent of parser output."""
from dataclasses import replace
from itertools import product
import unittest

from validation_scripts import claim_fact_binding as binding
from validation_scripts import content_enrichment_core as core
from validation_scripts.tests.test_content_semantic_atoms import (
    binding as workflow, chain_for, full, local,
)


class RelationMatrix(unittest.TestCase):
    def check(self, source, claim, valid, *dims):
        with self.subTest(source=source, claim=claim):
            def fresh():
                return chain_for("", claim, source, ("quantitative_anchor", *dims))
            if valid:
                full(fresh())
            else:
                with self.assertRaises(workflow.Blocked):
                    full(fresh())
            self.assertEqual(not local(fresh()), valid)

    def test_attribution(self):
        labels = (("투자액은", "지원액은"), ("A사는", "B사는"),
                  ("동부 공장은", "서부 공장은"), ("총액은", "평균은"),
                  ("A사", "B사"), ("동해 공장", "북해 공장"),
                  ("A사 투자액은", "B사 투자액은"), ("회수액은", "차감액은"))
        for (a, b), join in product(labels, (" 및 ", "이고 ", ", ", " 그리고 ")):
            source = f"{a} 3억5천만원{join}{b} 4억5천만원이다."
            self.check(source, f"{a} 350000000원{join}{b} 450000000원이다.", True)
            self.check(source, f"{a} 450000000원{join}{b} 350000000원이다.", False)
            self.check(source, f"{a} 450000000원이다.", False)

    def test_event_scope(self):
        for a, b, dims in (
            ("집행했다", "집행하지 않았다", ()),
            ("투자할 계획이다", "투자했다", ("boundary_or_uncertainty",)),
            ("투자했다", "투자하지 않았다", ()),
            ("집행했다", "집행할 계획이다", ("boundary_or_uncertainty",)),
            ("승인했다", "승인하지 않았다", ("changed_state",)),
        ):
            source = f"A사는 3억원을 {a}. B사는 4억원을 {b}."
            self.check(source, source, True, *dims)
            self.check(source, f"A사는 3억원을 {b}. B사는 4억원을 {a}.", False, *dims)

    def test_period_subset(self):
        for scope, join in product(("매출액은", "A사 투자액은"), (" 및 ", " 그리고 ", ", ")):
            source = f"{scope} 2024년 3억5천만원{join}2025년 4억5천만원이다."
            for year, value in product((2024, 2025), (350000000, 450000000)):
                self.check(source, f"{scope} {year}년 {value}원이다.",
                           (year == 2024) == (value == 350000000))
            self.check(source, "B사 투자액은 2025년 450000000원이다.", False)

    def test_basis(self):
        for amount, gap in product(("4만5천t", "45000톤", "4만5천톤", "45000t"),
                                   (" ", "  ", "\t", "\u00a0")):
            source = f"생산능력은 {amount}{gap}LCE이다."
            self.check(source, "생산능력은 45000t LCE이다.", True)
            self.check(source, "생산능력은 45000t이다.", False)

    def test_qualified_relations(self):
        for source, wrong in (
            ("투자액은 3억원에서 4억원으로 증가했다.", "투자액은 3억원에서 4억원으로 감소했다."),
            ("투자액은 승인되면 3억원이다.", "투자액은 3억원이다."),
            ("총액은 3억원 중 1억원이다.", "총액은 1억원 중 3억원이다."),
            ("평균은 3억원이다.", "총액은 3억원이다."),
            ("A사 투자액은 3억원이다.", "B사 투자액은 3억원이다."),
        ):
            self.check(source, source, True)
            self.check(source, wrong, False)

    def test_no_cross_quote_assembly(self):
        issues = core.korean_claim_issues(
            "fact", "A사는 3억원을 집행했다.",
            ["A사는 3억원을 집행할 계획이다.", "B사는 3억원을 집행했다."],
            "quantitative_anchor")
        self.assertTrue(issues)

    def test_tampered_fact(self):
        fact, = binding.facts("A사는 3억원이다")
        for altered in (replace(fact, label="B사"), replace(fact, start=0), replace(fact, end=fact.end-1),
                        replace(fact, sentence="A사는 4억원이다")):
            self.assertIsNotNone(binding.mismatch([(fact,)], [(altered,)]))

    def test_positional_and_explicit_attribution(self):
        for join in (" 및 ", ", ", " 그리고 "):
            source = f"A사와 B사는 각각 3억원{join}4억원이다."
            self.check(source, source, True)
            self.check(source, f"A사와 B사는 각각 4억원{join}3억원이다.", False)
            self.check(source, f"B사와 A사는 각각 3억원{join}4억원이다.", False)
        for link in (" 및 ", ", ", "이고 "):
            self.check(f"A사는 3억원{link}B사는 4억원이다.", "4억원이다.", False)
        source = "동부 공장은 63 MW 및 서부 공장은 42 MW이다."
        self.check(source, "서부 공장은 42 MW 및 동부 공장은 63 MW이다.", True)
        self.check(source, "서부 공장은 63 MW 및 동부 공장은 42 MW이다.", False)

    def test_unlisted_headings(self):
        for (left, right), separator, join in product(
            (("투자액", "지원액"), ("착수비", "잔금"), ("운임", "수수료")),
            (" ", ": ", "： ", " : "), (" 및 ", " 그리고 ", ", "),
        ):
            a, b = left + separator, right + separator
            source = f"{a}3억5천만원{join}{b}4억5천만원이다."
            self.check(source, f"{a}350000000원{join}{b}450000000원이다.", True)
            self.check(source, f"{b}450000000원{join}{a}350000000원이다.", True)
            self.check(source, f"{a}450000000원{join}{b}350000000원이다.", False)
            self.check(source, f"{a}450000000원이다.", False)
