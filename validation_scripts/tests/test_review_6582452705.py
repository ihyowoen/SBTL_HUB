"""Range endpoints and presentation whitespace in Korean 0.6 claims."""
import unittest

from validation_scripts.tests.test_content_semantic_atoms import binding, chain_for, full, local


class Review6582452705(unittest.TestCase):
    def check(self, quote, claim, valid):
        for runner in (full, local):
            with self.subTest(path=runner.__name__, quote=quote, claim=claim):
                chain = chain_for("", claim, quote)
                if runner is local:
                    self.assertEqual(not local(chain), valid)
                elif valid:
                    full(chain)
                else:
                    with self.assertRaises(binding.Blocked):
                        full(chain)

    def test_ranges(self):
        for template in ("{}에서 {} 사이", "{} 내지 {}", "{}부터 {}까지",
                         "{}과 {} 사이", "{}에서\n{} 사이"):
            quote = "투자액은 " + template.format("3억5천만원", "4억5천만원") + "이다."
            self.check(quote, quote, True)
            normalized = template.format("350000000원", "450000000원")
            self.check(quote, f"투자액은 {normalized}이다.", True)
            for amount in ("350000000원", "450000000원"):
                self.check(quote, f"투자액은 {amount}이다.", False)
            reverse = template.format("450000000원", "350000000원")
            self.check(quote, f"투자액은 {reverse}이다.", False)

    def test_incomplete_range_and_unrelated_value(self):
        self.check("투자액은 3억5천만원내지 4억5천만원이다.", "투자액은 450000000원이다.", False)
        self.check("투자액은 3억5천만원에서 4억5천만원씩이다.", "투자액은 350000000원이다.", False)
        self.check("투자액은 3억5천만원에서 4억5천만원 사이이다. 매출액은 20억원이다.",
                   "매출액은 20억원이다.", True)

    def test_line_wrap(self):
        for gap in ("\n", "\r\n", "\n  \t", "\u00a0"):
            quote = f"매출액은{gap}20억원이다."
            self.check(quote, quote, True)
            self.check(quote, "매출액은 20억원이다.", True)
            self.check(quote, "영업이익은 20억원이다.", False)
            self.check(f"매출액은 최대{gap}20억원이다.", "매출액은 20억원이다.", False)
