"""Independent acceptance and rejection controls for scope-preserving conversion."""
import unittest
from itertools import product

from validation_scripts import content_enrichment_core as core
from validation_scripts.tests.test_content_semantic_atoms import binding, chain_for, full, local
from validation_scripts.tests.test_ko_operator_matrix import decisions


class PropositionScopeTests(unittest.TestCase):
    def check(self, source, claim, allowed):
        with self.subTest(source=source, claim=claim):
            self.assertEqual(decisions(source, claim), dict(full=allowed, local=allowed))

    def test_preservation_and_erasure(self):
        for form in ("하루 {}이다", "{} 한도이다", "{} 전후이다", "{}으로 추산된다",
                     "{}으로 알려졌다", "{}(세전)이다", "{}(세후)이다", "{} 상당이다",
                     "{}(내부검산분)이다", "{}, 가안이다", "{}, 이사회 동의 후",
                     "{}, 6월 기준이다", "{}(세금 별도)이다"):
            source = "투자액은 " + form.format("3억5천만원") + "."
            self.check(source, "투자액은 350000000원이다.", False)
            self.check(source, source.replace("3억5천만원", "350000000원"), True)

    def test_provisional_requires_declared_uncertainty(self):
        for source in ("투자액은 3억5천만원(잠정)이다.", "잠정, 투자액은 3억5천만원이다."):
            self.check(source, "투자액은 350000000원이다.", False)
            claim = source.replace("3억5천만원", "350000000원")
            chain = chain_for("", claim, source, ("quantitative_anchor", "boundary_or_uncertainty"))
            full(chain)
            self.assertFalse(local(chain))

    def test_repeated_values_do_not_exchange_scope(self):
        forms = ("하루 {}", "{} 한도", "{} 전후", "{}(세전)", "{}(세후)", "{}(산정안)")
        for first, second in product(forms, repeat=2):
            quote = f"투자액은 {first.format('3억5천만원')} 및 지원액은 {second.format('3억5천만원')}이다."
            self.check(quote, "투자액은 " + first.format("350000000원") + "이다.", True)
            self.check(quote, "투자액은 " + second.format("350000000원") + "이다.", first == second)

    def test_no_cross_quote_borrowing(self):
        quotes = ["투자액은 3억5천만원 한도이다.", "지원액은 3억5천만원이다."]
        claim = "투자액은 350000000원이다."
        issues = core.korean_claim_issues("fact", claim, quotes, "quantitative_anchor")
        self.assertEqual(issues[0].disposition, "EDITORIAL_REVIEW")
        self.assertFalse(core.korean_claim_issues("fact", claim, quotes + [claim], "quantitative_anchor"))

    def test_routes(self):
        for source, expected in (("세전", "FACT_CONTRADICTION"), ("산정안", "EDITORIAL_REVIEW")):
            issues = core.korean_claim_issues("fact", "투자액은 350000000원(세후)이다.",
                                              [f"투자액은 3억5천만원({source})이다."], "quantitative_anchor")
            self.assertEqual(issues[0].disposition, expected)

    def test_followup_caveat(self):
        target = "투자액은 350000000원이다."
        for sep, note in product((". ", "; ", "\n"), ("잠정치다", "단, 잠정치다", "해당 금액은 세전이다")):
            self.check("투자액은 3억5천만원이다" + sep + note + ".", target, False)
        self.check("투자액은 3억5천만원이다. 단, 실사 결과에 따라 조정.", target, False)
        for note in ("이 금액은 아직 내부 승인 전이다.", "이는 기본분에 한한다.",
                     "해당 수치는 2025년 기준이다."):
            self.check("투자액은 3억5천만원이다. " + note, target, False)
        self.check("투자액은 3억5천만원이다. 지원액은 잠정치다.", target, True)
        self.check("투자액은 3억5천만원이다. 지원액은 7천만원이다. 단, 잠정치다.", target, True)

    def test_paired_scope_matrix(self):
        # Expected outcomes are fixed by construction, independent of parser vocabulary.
        forms = ("하루 {}이다", "{} 한도이다", "{} 전후이다", "{}으로 추산된다",
                 "{}(세전)이다", "{}(계산상한액)이다", "{}(가계약분)이다",
                 "{}, 조건 성취 후", "{}, 확정 전", "{} 수준이다", "약 {}이다", "{}(별도산출분)이다")
        amounts = (("3억5천만원", "350000000원"), ("7천만원", "70000000원"))
        for label, form, (raw, number) in product(("투자액", "지원액", "사업비", "계약금액"), forms, amounts):
            topic = label + ("는 " if label == "사업비" else "은 ")
            quote = topic + form.format(raw) + "."
            self.check(quote, topic + form.format(number) + ".", True)
            self.check(quote, topic + number + "이다.", False)

    def test_accounting_basis_is_not_a_supply_event(self):
        for word in ("공급", "공급망", "수요", "공급가액 및 공급망"):
            self.assertIn("demand_supply", binding._signal_counter("transmission_path", word))
        self.assertNotIn("demand_supply", binding._signal_counter("transmission_path", "공급가액"))
        self.check("보조금은 4억2천만원(공급가액)이다.", "보조금은 420000000원(공급가액)이다.", True)
        self.check("보조금은 4억2천만원(공급가액)이다.", "보조금은 420000000원이다.", False)

    def test_safe_controls(self):
        self.check("투자액은 3억5천만원입니다.", "투자액은 350000000원이다.", True)
        self.check("투자액은 3억5천만원(부가세는 별도)이다.", "투자액은 350000000원(부가세 별도)이다.", True)
        self.check("투자액은 3억5천만원, 지원액은 7천만원이다.", "투자액은 350000000원이다.", True)
        self.check("하루 3억5천만원이다.", "350000000원이다.", False)
