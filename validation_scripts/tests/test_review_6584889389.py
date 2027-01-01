"""Regression and counterexamples for Claude Code review 6584889389."""
import unittest

from validation_scripts import content_claim_relations as relations
from validation_scripts import content_enrichment_core as core
from validation_scripts.tests.test_ko_operator_matrix import decisions


class ScopeRegression(unittest.TestCase):
    def check(self, source, claim, expected):
        with self.subTest(source=source, claim=claim):
            self.assertEqual(decisions(source, claim), dict(full=expected, local=expected))

    def test_translation(self):
        for quote in ("The utilization rate was 85%.", "Utilization reached 85%.",
                      "Capacity utilization stood at 85%."):
            self.check(quote, "가동률은 85%이다.", True)
            self.check(quote, "회수율은 85%이다.", False)
        for quote in ("Utilization was below 85%.", "Utilization may reach 85%."):
            self.check(quote, "가동률은 85%이다.", False)
        self.check("The utilization rate was 85%.", "가동률이 85%였다.", True)
        for claim, valid in (("이사회는 투자를 승인했다.", True), ("회사는 투자를 승인했다.", False),
                             ("이사회가 투자를 승인하였다.", True), ("이사회는 계획을 승인했다.", False),
                             ("이사회는 투자를 승인하지 않았다.", False)):
            issues = core.korean_claim_issues("fact", claim,
                                              ["The board approved the investment."], "changed_state")
            self.assertEqual(bool(issues), not valid)

    def test_basis(self):
        for claim in ("회사는 3억원을 지급했다.", "LG 에너지솔루션은 3억원을 투자했다."):
            for basis in ("협약", "계약", "합의"):
                self.check(basis + "에 따라 " + claim, claim, True)
            self.check("승인 여부에 따라 " + claim, claim, False)

    def test_annotation_scope(self):
        # Unsupported compound syntax must also fail closed.
        for note in ("subject to approval", "hors taxes"):
            self.check(f"투자액은 3억5천만원({note})이다.", "투자액은 350000000원이다.", False)
        for note in ("ex VAT", "EX TAX", "税抜"):
            source = f"투자액은 3억5천만원({note})이다."
            self.check(source, "투자액은 350000000원이다.", False)
            self.check(source, f"투자액은 350000000원({note})이다.", True)
            self.check(source, "투자액은 350000000원(incl VAT)이다.", False)

    def test_marker(self):
        self.check("수익은 (3억5천만원)\n- 원가이다.", "수익은 350000000원이다.", False)
        for name in ("보조금", "환급액", "할인", "보조금 1억원"):
            self.check("투자액은 3억원\n- " + name, "투자액은 3억원이다.", False)
        self.assertEqual(core._claim_text("- 매출 20억원\n- 비용 5억원"), "매출 20억원\n비용 5억원")

    def test_caveats(self):
        for note in ("이사회는 아직 의결하지 않았다", "회사는 이사회 승인을 받아야 한다",
                     "추가 승인이 필요하다", "이사회는 승인을 보류했다"):
            for sep in (", ", "이다. "):
                self.check("투자액은 3억5천만원" + sep + note + ".", "투자액은 350000000원이다.", False)
        self.check("투자액은 3억5천만원이다. 지원액은 4억원이며 추가 승인이 필요하다.",
                   "투자액은 350000000원이다.", True)

    def keys(self, text):
        return relations.metric_quantity_relations(text, lambda *args: ["가온사"])

    def test_metric(self):
        self.check("매출액은 2024년 20억원이다.", "매출은 2024년 20억원이다.", True)
        self.check("매출은 2024년 20억원이다.", "매출액은 2024년 20억원이다.", True)
        self.check("매출액은 2024년 20억원이다.", "이익은 2024년 20억원이다.", False)
        left = self.keys("매출액은 2024년 20억원이다.")
        self.assertTrue(left)
        self.assertEqual(left, self.keys("매출은 2024년 20억원이다."))
        self.assertNotEqual(left, self.keys("이익은 2024년 20억원이다."))

    def test_offsets(self):
        def resolve(text, start, end):
            self.assertTrue(text[start:end].startswith("매출액"))
            return ["가온사"]
        text = "가온사  매출액은 2025년 4월 7억원 및 2025년 5월 8억원이다."
        self.assertEqual(len(relations.metric_quantity_relations(text, resolve)), 2)

    def test_quarter(self):
        keys = self.keys("출력은 2024년 1분기 50 MW이다.")
        self.assertTrue(keys)
        self.assertEqual(keys, self.keys("출력은 50 MW 2024년 1분기"))
        self.assertEqual(next(iter(keys))[3], "2024 q1")
        self.assertNotEqual(keys, self.keys("출력은 2024년 2분기 50 MW이다."))
        self.assertNotEqual(relations._canonical_metric_observation("by", "Q1 2024"), "2024 q1")

    def test_visible(self):
        self.assertEqual(core._normalize_text("- [단독] 배터리 공장 착공"), "[단독] 배터리 공장 착공")
        for text in ("* 참고 사항", "- (3억원)", "- USD 50", "+ 3억원", "> 20 MW"):
            self.assertEqual(core._normalize_text(text), text)
