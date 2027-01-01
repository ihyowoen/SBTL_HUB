"""Regression pairs for review 6583860930, checked through both 0.6 paths."""
from itertools import product
import unittest

from validation_scripts.tests.test_content_field_grounding_contract import fixture, mutate_sources, bound
from validation_scripts.tests.test_content_semantic_atoms import local, binding
from validation_scripts.tests.test_ko_operator_matrix import decisions


class SignedScopeReview(unittest.TestCase):
    def check(self, source, claim, expected):
        with self.subTest(source=source, claim=claim):
            self.assertEqual(decisions(source, claim), dict(full=expected, local=expected))

    def test_signed_factors(self):
        for link, factor in product(("의", "중", "대비"),
                                    ("(-20%)", "（−20%）", "[+20%]", "-(20%)", "(약 -20%)")):
            source = f"지원액은 3억5천만원 {link} {factor}이다."
            self.check(source, "지원액은 350000000원이다.", False)
            self.check(source, f"지원액은 350000000원 {link} (20%)이다.", False)
            self.check(source, source.replace("3억5천만원", "350000000원"), True)

    def test_nested_signs(self):
        for outer, inner in product(("-", "+", "−"), repeat=2):
            source = f"투자액은 {outer}({inner}(3억5천만원))이다."
            self.check(source, f"투자액은 {inner}(350000000원)이다.", False)
            self.check(source, source.replace("3억5천만원", "350000000원"), True)

    def test_adjacent_signs_and_letter_multipliers(self):
        for signs in ("--", "− -", "+-"):
            self.check(f"투자액은 {signs}(3억5천만원)이다.", "투자액은 -(350000000원)이다.", False)
        for op in ("x", "Ｘ", "×"):
            self.check(f"투자액은 3억5천만원 {op} - (2)이다.", "투자액은 350000000원이다.", False)
        self.check("지원액은 3억5천만원 대비 (−20%)이다.", "지원액은 350000000원 대비 (-20.0%)이다.", True)

    def test_shared_scalar(self):
        for first in ("3억5천만원 × -(2)", "3억5천만원 ÷ +(2)", "3억5천만원 × −(2)",
                      "3억5천만원 대비 (-20%)", "3억5천만원"):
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
