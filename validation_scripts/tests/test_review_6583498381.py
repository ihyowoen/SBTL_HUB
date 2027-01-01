"""Paired semantic controls for review 6583498381."""
from itertools import product
import unittest

from validation_scripts.tests.test_ko_operator_matrix import decisions


class AttributionReview(unittest.TestCase):
    def check(self, source, claim, expected):
        with self.subTest(source=source, claim=claim):
            self.assertEqual(decisions(source, claim), dict(full=expected, local=expected))

    def test_unknown_headings(self):
        for (a, b), link in product((
            ("착수비(원):", "잔금(원):"), ("기본 운임", "추가 운임"),
            ("계약 [A]：", "계약 [B]："), ("기본/운임:", "별도/운임:"),
        ), (" 및 ", " 그리고 ", ", ")):
            source = f"{a} 3억5천만원{link}{b} 4억5천만원이다."
            self.check(source, f"{a} 350000000원{link}{b} 450000000원이다.", True)
            self.check(source, f"{b} 450000000원{link}{a} 350000000원이다.", True)
            self.check(source, f"{a} 450000000원{link}{b} 350000000원이다.", False)
            self.check(source, "450000000원이다.", False)

    def test_limit_follows_its_own_label(self):
        for first, second in product(("최대", "최소"), repeat=2):
            source = f"투자액은 {first} 3억원 및 지원액은 {second} 4억원이다."
            self.check(source, f"지원액은 {second} 4억원 및 투자액은 {first} 3억원이다.", True)
            self.check(source, f"지원액은 {second} 3억원 및 투자액은 {first} 4억원이다.", False)
            self.check(source, f"지원액은 4억원 및 투자액은 {first} 3억원이다.", False)
            if first != second:
                self.check(source, f"지원액은 {first} 4억원 및 투자액은 {second} 3억원이다.", False)

    def test_period_placement_and_budget(self):
        source = "투자액은 2024년 3억원 및 2025년 4억원이다."
        for claim in ("2024년 투자액은 3억원이다.", "투자액은 2025년 4억원이다.",
                      "투자액은 2024년 3억원이다. 투자액은 2025년 4억원이다.",
                      "2025년 투자액은 4억원이다. 투자액은 2024년 3억원이다."):
            self.check(source, claim, True)
        for claim in ("2024년 지원액은 3억원이다.", "2024년 투자액은 4억원이다.",
                      "2024년 3억원이다.", "2024년 투자액은 3억원이다. " * 2,
                      "투자액은 2024년 4억원이다. 투자액은 2025년 3억원이다."):
            self.check(source, claim, False)

    def test_operands(self):
        for op, gap in product("xXｘＸ", ("", " ", "\t")):
            source = f"투자액은 3억5천만원 {op}{gap}2이다."
            self.check(source, source, True)
            self.check(source, "투자액은 350000000원이다.", False)
