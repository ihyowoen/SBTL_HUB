"""Sentence and list boundaries must not transfer or discard restrictions."""
from itertools import product
import unittest

from validation_scripts import content_enrichment_core as core
from validation_scripts.tests.test_ko_operator_matrix import decisions


class IndependentStatements(unittest.TestCase):
    def check(self, source, claim, expected):
        with self.subTest(source=source, claim=claim):
            self.assertEqual(decisions(source, claim), dict(full=expected, local=expected))

    def test_approval_ownership(self):
        self.check("투자액은 3억5천만원이다. 단, 지원액은 4억원이며 승인이 필요하다.",
                   "투자액은 350000000원이다.", True)
        for subject, note in product(("지원액은", "보조금은", "세금은"),
                                     ("승인이 필요하다", "최종 허가가 필요하다")):
            source = f"투자액은 3억5천만원이다. {subject} 4억원이며 {note}."
            self.check(source, "투자액은 350000000원이다.", True)
            self.check(source, f"{subject} 400000000원이다.", False)
            self.check(source, f"{subject} 400000000원이며 {note}.", True)
            self.check(f"투자액은 3억5천만원이다. {note}.", "투자액은 350000000원이다.", False)

    def test_independent_bullets(self):
        for marker, label in product("-+*", ("세금은", "비용은", "수수료는", "부가세는")):
            source = f"투자액은 3억원이다.\n{marker} {label} 1억원이다.\n{marker} 지원액은 2억원이다."
            self.check(source, "지원액은 200000000원이다.", True)
            self.check(source, "투자액은 300000000원이다.", True)
            self.check(source, "지원액은 100000000원이다.", False)

    def test_wrapped_expression_then_item(self):
        for marker in "-+*":
            source = f"투자액은 3억원\n{marker} 세금\n- 지원액은 2억원이다."
            self.assertEqual(core._claim_text(source), f"투자액은 3억원 {marker} 세금\n지원액은 2억원이다.")
            self.check(source, "투자액은 300000000원이다.", False)
            self.check(source, "지원액은 200000000원이다.", True)
