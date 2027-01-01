"""Regression pairs for review 6583764638, checked through both 0.6 paths."""
from itertools import product
import unittest

from validation_scripts.tests.test_content_field_grounding_contract import fixture, mutate_sources, bound
from validation_scripts.tests.test_content_semantic_atoms import local, binding
from validation_scripts.tests.test_ko_operator_matrix import decisions


class OperandReview(unittest.TestCase):
    def check(self, source, claim, expected):
        with self.subTest(source=source, claim=claim):
            self.assertEqual(decisions(source, claim), dict(full=expected, local=expected))

    def test_grouped_factors(self):
        for wrap, link in product(("({})", "（{}）", "[({})]"), ("대비", "의", "중")):
            source = f"지원액은 3억5천만원 {link} {wrap.format('20%')}이다."
            self.check(source, "지원액은 350000000원이다.", False)
            self.check(source, f"지원액은 350000000원 {link} {wrap.format('20.0%')}이다.", True)
            self.check(source, f"지원액은 350000000원 {link} (30%)이다.", False)

    def test_factor_equivalence(self):
        source = "지원액은 3억5천만원 대비 (20%)이다."
        self.check(source, "지원액은 350000000원 대비 20.0%이다.", True)
        for factor in ("(약 20%)", "약 (20%)", "(20%]"):
            self.check(f"지원액은 3억5천만원 대비 {factor}이다.", "지원액은 350000000원이다.", False)

    def test_tax_particles(self):
        for noun in ("부가세는", "부가가치세가", "VAT는", "세금은"):
            source = f"투자액은 3억5천만원({noun} 별도)이다."
            self.check(source, "투자액은 350000000원이다.", False)
            self.check(source, f"투자액은 350000000원({noun} 포함)이다.", False)
            self.check(source, f"투자액은 350000000원({noun} 별도)이다.", True)

    def test_unary(self):
        for sign, wrap in product(("-", "−", "+", "＋"), ("({})", "（{}）", "[({})]")):
            source = f"투자액은 {sign}{wrap.format('3억5천만원')}이다."
            self.check(source, "투자액은 350000000원이다.", False)
            self.check(source, f"투자액은 {sign}{wrap.format('350000000원')}이다.", True)

    def test_signed_group(self):
        source = "투자액은 -(3억5천만원 × 2)이다."
        self.check(source, "투자액은 −(350000000원 × 2)이다.", True)
        self.check(source, "투자액은 350000000원 × 2이다.", False)
        self.check(source, "투자액은 +(350000000원 × 2)이다.", False)

    def test_shared_scalar(self):
        for first in ("3억5천만원 × 2", "3억5천만원 ÷ 2", "2 × 3억5천만원",
                      "-(3억5천만원)", "3억5천만원"):
            chain = fixture(duplicate=True)
            quote = f"투자액은 {first}이다. 투자액은 3억5천만원이다."
            mutate_sources(chain, lambda sources: sources[0].update(source_quote=quote))
            for stage in ("C", "0.4", "0.5"):
                chain[stage][0].update(fact="", sub="")
            chain["0.6"][0].update(fact="투자액은 350000000원이다.",
                                  sub="투자액은 350000000원입니다.")
            with self.subTest(first=first):
                if first == "3억5천만원":
                    bound(chain)
                    self.assertFalse(local(chain))
                else:
                    with self.assertRaises(binding.Blocked):
                        bound(chain)
                    self.assertTrue(local(chain))
