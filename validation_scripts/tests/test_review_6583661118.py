"""Full/local controls for review 6583661118."""
import unittest
from itertools import product

from validation_scripts.tests.test_ko_operator_matrix import decisions


class ClaimBoundaryTests(unittest.TestCase):
    def check(self, source, claim, valid):
        with self.subTest(source=source, claim=claim):
            self.assertEqual(decisions(source, claim), dict(full=valid, local=valid))

    def test_visible_list(self):
        for bullet, newline in product(("- ", "+ ", "* ", "> - "), ("\n", "\r\n")):
            quote = f"{bullet}매출액은 20억원{newline}{bullet}영업이익은 5억원"
            self.check(quote, quote, True)
            self.check(quote, "영업이익은 5억원이다.", True)
            self.check(quote, quote.replace("20억", "5억").replace("이익은 5", "이익은 20"), False)

    def test_wrapped_blockquote(self):
        for gap in ("\n> ", "\r\n> ", "\n> > "):
            quote = f"> 동부 공장은{gap}최대 63 MW이다."
            self.check(quote, "동부 공장은 최대 63 MW이다.", True)
            self.check(quote, "서부 공장은 최대 63 MW이다.", False)
            self.check(quote, "동부 공장은 63 MW이다.", False)

    def test_grouped_product(self):
        for template in ("({}) x 2", "{} (x2)", "({}) X (2)", "（{}） × 2",
                         "({}) x2", "{} (X 2)", "({}) * 2"):
            quote = "투자액은 " + template.format("3억5천만원") + "이다."
            self.check(quote, quote.replace("3억5천만원", "350000000원"), True)
            self.check(quote, "투자액은 350000000원이다.", False)

    def test_ratio(self):
        for suffix in ("대비 20%", "대비 20퍼센트", "대비 약 20%", "대비 1.5배"):
            quote = f"지원액은 3억5천만원 {suffix}이다."
            self.check(quote, f"지원액은 350000000원 {suffix}이다.", True)
            self.check(quote, "지원액은 350000000원이다.", False)

    def test_tax(self):
        for tag, status in product(("부가세", "부가가치세", "VAT"), ("별도", "포함", "제외")):
            quote = f"투자액은 3억5천만원({tag} {status})이다."
            self.check(quote, f"투자액은 350000000원({tag} {status})이다.", True)
            self.check(quote, "투자액은 350000000원이다.", False)
            other = "별도" if status == "포함" else "포함"
            self.check(quote, f"투자액은 350000000원({tag} {other})이다.", False)

    def test_currency_conflict_is_still_unresolved(self):
        for annotation in ("(USD)", "(VAT)", "(VAT 포함 USD)", "(VAT 별도) USD"):
            self.check(f"투자액은 3억5천만원{annotation}이다.", "투자액은 350000000원이다.", False)
