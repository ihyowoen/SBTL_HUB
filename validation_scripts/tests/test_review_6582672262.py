"""Symbolic ranges must not authorize standalone endpoints."""
import unittest

from validation_scripts.tests.test_ko_operator_matrix import decisions


class SymbolicRangeTests(unittest.TestCase):
    def check(self, source, claim, valid):
        with self.subTest(source=source, claim=claim):
            self.assertEqual(decisions(source, claim), dict(full=valid, local=valid))

    def test_range_not_scalar(self):
        for char in "∼～〜–—―‐‑‒﹏…⋯":
            for space in ("", " "):
                sep = space + char + space
                quote = f"투자액은 3억5천만원{sep}4억5천만원이다."
                for amount in ("350000000원", "450000000원"):
                    self.check(quote, f"투자액은 {amount}이다.", False)
                self.check(quote, f"투자액은 350000000원{sep}450000000원이다.", True)
                self.check(quote, f"투자액은 450000000원{sep}350000000원이다.", False)

    def test_one_endpoint_unavailable(self):
        for sep in "∼～〜–—−﹣－~-":
            self.check(f"투자액은 3억5천만원{sep}4억5천만원씩이다.", "투자액은 350000000원이다.", False)
            self.check(f"투자액은 3억5천만원씩{sep}4억5천만원이다.", "투자액은 450000000원이다.", False)

    def test_scope(self):
        self.check("투자액은 3억원∼4억원이다. 매출액은 20억원이다.", "매출액은 20억원이다.", True)
        self.check("투자액은 3억원∼4억원이다.", "투자액은 3억원∼5억원이다.", False)
        self.check("투자액은 3억원∼4억원이다.", "투자액은 3억원 또는 4억원이다.", False)
        self.check("투자액은 3억원∼4억원이다.", "투자액은 3억원에서 4억원으로 늘었다.", False)
        for sep in "∼～〜–—−﹣－~-":
            self.check(f"투자액은 3억원{sep}4억원이다.", "투자액은 3억원이다.", False)
        self.check("투자액은 ∼3억5천만원이다.", "투자액은 350000000원이다.", False)
        self.check("정격 출력은 20 MW∼30 MW이다.", "정격 출력은 20 MW이다.", False)
        self.check("정격 출력은 20 MW∼30 MW이다.", "20 MW", False)
        self.check("20 MW∼30 MW", "20 MW", False)
        self.check("20 MW∼30 MW", "20 MW～30 MW", True)
        self.check("투자액은 3억5천만원∼4억5천만원이다.", "투자액은 350000000원～450000000원이다.", True)
        self.check("투자액은 3억원이다.", "투자액은 300000000원이다.", True)
