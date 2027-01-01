"""Total and part must remain paired even across unit conversions."""
from itertools import product
import unittest

from validation_scripts.tests.test_ko_operator_matrix import decisions


class TotalPartTests(unittest.TestCase):
    def check(self, source, claim, valid):
        with self.subTest(source=source, claim=claim):
            self.assertEqual(decisions(source, claim), dict(full=valid, local=valid))

    def test_total_part_pairs(self):
        for link, total, part in product(
            (" 중 ", " 중에서 ", " 가운데 ", " 중, ", " 중\n", " 중 투자액은 ", "중 ", " 중"),
            ("3억5천만원", "350000000원"), ("1억원", "100000000원"),
        ):
            source = f"투자액은 {total}{link}{part}이다."
            self.check(source, f"투자액은 350000000원{link}100000000원이다.", True)
            for claim in ("투자액은 350000000원이다.", "350000000 KRW",
                          f"투자액은 1억원{link}3억5천만원이다.",
                          "투자액은 3억5천만원 또는 1억원이다.",
                          "투자액은 3억5천만원에서 1억원 사이이다."):
                self.check(source, claim, False)

    def test_scope_and_incomplete_part(self):
        source = "투자액은 3억5천만원 중 1억원이다."
        self.check(source + " 매출액은 4억원이다.", "매출액은 400000000원이다.", True)
        self.check(source, "투자액은 3억5천만원 중 2억원이다.", False)
        self.check("투자액은 3억5천만원 중 1억2천만원씩이다.", "투자액은 350000000원이다.", False)
        self.check("투자액은 3억5천만원 중 일부이다.", "투자액은 350000000원이다.", False)
        self.check("투자액은 3억5천만원이다.", "투자액은 350000000원이다.", True)
        self.check("투자액은 3억5천만원 중 1억원 중 5천만원이다.", source, False)
