"""Positive and adversarial controls for reviews 6584720864 and 6584752115."""
import unittest

from validation_scripts import content_claim_relations as relations
from validation_scripts import content_enrichment_core as core
from validation_scripts.tests.test_ko_operator_matrix import decisions
from validation_scripts.tests.test_stage_a_bounded_candidate_routes import candidate, errors


class ReviewBoundaryTests(unittest.TestCase):
    def check(self, source, claim, expected):
        with self.subTest(source=source, claim=claim):
            self.assertEqual(decisions(source, claim), dict(full=expected, local=expected))

    def test_approval(self):
        for note in ("최종 승인이 필요하다", "이사회 동의가 필요하다", "허가를 받아야 한다"):
            source = f"투자액은 3억5천만원, {note}."
            self.check(source, "투자액은 350000000원이다.", False)
            self.check(source, source.replace("3억5천만원", "350000000원"), True)
        self.check("투자액은 3억5천만원, 대표는 김철수이다.", "투자액은 350000000원이다.", True)

    def test_extended_note(self):
        source = "투자액은 3억5천만원이다. 단, 세전이며 변경될 수 있다."
        for tail in ("세전이며 변경될 수 있다.", "세전이다.", "세후이며 변경될 수 있다."):
            self.check(source, "투자액은 350000000원이다. " + tail, tail.startswith("세전이며"))

    def test_multiple_notes(self):
        for a, b in (("세전", "부가세 별도"), ("부가세 별도", "세전")):
            source = f"투자액은 3억원에서 4억원으로 늘었다. 단, {a}이다. 다만, {b}이다."
            for tail in (f" {a}이다. {b}이다.", f" {a}이다.", f" {b}이다.", ""):
                self.check(source, "투자액은 400000000원이다." + tail, tail.count("이다.") == 2)

    def test_translation_preserves_actor_and_metric(self):
        self.check("Utilization was 85%.", "가동률은 85%이다.", True)
        self.check("Utilization was 85%.", "회수율은 85%이다.", False)
        self.check("Utilization was below 85%.", "가동률은 85%이다.", False)
        for actor in ("이사회", "회사"):
            issues = core.korean_claim_issues("fact", actor + "는 계획을 승인했다.",
                                              ["The board approved the plan."], "changed_state")
            self.assertEqual(bool(issues), actor != "이사회")

    def test_list_boundaries(self):
        items = ["투자액은 3억원이다.", "지원액은 4억원이다."]
        text = core.visible_claim_text(items, "")
        self.assertFalse(core.korean_claim_issues("implication", text, items, "quantitative_anchor"))
        self.assertTrue(core.korean_claim_issues("implication", text, items[:1] + ["매출은 4억원이다."],
                                                 "quantitative_anchor"))

    def test_visible_normalization(self):
        for op in "-+*":
            text = "투자액은 3억원\n" + op + " 세금"
            self.assertEqual(core._normalize_text(text), text.replace("\n", " "))
        for value in ('"인용" 내용', '(인용) 내용'):
            self.assertEqual(core._normalize_text("- " + value), value)
        self.assertEqual(core._normalize_text("- (3억원)"), "- (3억원)")

    def test_contract(self):
        claim = "회사는 3억원을 투자했다."
        self.check("계약에 따라 " + claim, claim, True)
        self.check("승인 여부에 따라 " + claim, claim, False)

    def test_sortable_objects(self):
        keys = relations.korean_relations("회사는 공장을 지급했다.")
        keys.update(relations.korean_relations("회사는 총 3억5천만원을 지급했다."))
        self.assertEqual(len(sorted(keys)), 2)
        self.assertTrue(all(isinstance(key[2], str) for key in keys))

    def test_period_identity(self):
        def keys(text):
            return relations.metric_quantity_relations(text, lambda *args: ["회사"])
        for left, right in (("2024년 상반기", "2024년 하반기"), ("1월", "2월"), ("지난해", "올해")):
            both = keys(f"매출액은 {left} 3억원 및 {right} 4억원이다.")
            one = keys(f"매출액은 {left} 3억원이다.")
            self.assertTrue(one)
            self.assertFalse(one - both)
            self.assertTrue(keys(f"매출액은 {right} 3억원이다.") - both)

    def test_month_is_not_a_metric_value(self):
        for join in (" 및 ", ", "):
            quote = f"가온사 매출액은 2025년 4월 7억원{join}2025년 5월 11억원이다."
            self.check(quote, "가온사 매출액은 2025년 5월 11억원이다.", True)
            self.check(quote, "가온사 매출액은 2025년 5월 7억원이다.", False)

    def test_weak_is_not_approval(self):
        for anchored in (False, True):
            item = candidate(anchored)
            gate = item["execution_credibility_gate"]
            gate["anchor_strength"] = "weak"
            self.assertFalse(errors(item))
            gate["anchor_strength"] = "strong"
            self.assertTrue(errors(item))
