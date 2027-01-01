"""Controls for semantic scope versus presentation changes."""
from itertools import product
import unittest

from validation_scripts.tests.test_ko_operator_matrix import decisions


class ScopePresentationReview(unittest.TestCase):
    def check(self, source, claim, expected=True):
        with self.subTest(source=source, claim=claim):
            self.assertEqual(decisions(source, claim), dict(full=expected, local=expected))

    def test_recurrence(self):
        for term in ("매 주", "매 월", "격 주", "매 분기"):
            source = f"투자액은 {term} 3억5천만원이다."
            self.check(source, f"투자액은 {term.replace(' ', '')} 350000000원이다.")
            self.check(source, "투자액은 350000000원이다.", False)
            self.check(source, "투자액은 매일 350000000원이다.", False)

    def test_caveat_and_change(self):
        for predicate, intro in product(("3억5천만원이다", "3억원에서 3억5천만원으로 늘었다",
                                         "5억원에서 3억5천만원으로 줄었다"), ("단, ", "다만, ", "")):
            source = f"투자액은 {predicate}. {intro}세전이다."
            for tail in ("이다. 세전이다.", "(세전)이다.", "이다. 단, 세전이다."):
                self.check(source, "투자액은 350000000원" + tail)
            for tail in ("이다.", "(세후)이다."):
                self.check(source, "투자액은 350000000원" + tail, False)
        source = "투자액은 3억원에서 4억원으로 늘었다. 단, 세전이다."
        self.check(source, "투자액은 400000000원이다. 단, 세전이다.")
        self.check(source, "투자액은 300000000원(세전)이다.", False)
        self.check(source.replace("세전", "부가세 별도"), "투자액은 400000000원(부가세 별도)이다.")
        self.check(source.replace("세전", "부가세 별도"), "투자액은 400000000원이다.", False)
        self.check("설비는 3 MW에서 4 MW로 늘었다. 단, 부가세 별도이다.", "설비는 4 MW이다.", False)
        self.check(source.replace("늘었다", "줄었다"), "투자액은 400000000원(세전)이다.", False)

    def test_independent_subject(self):
        for side in ("대표는 김철수", "본사는 서울"):
            for source in (side + ", 투자액은 3억5천만원이다.", "투자액은 3억5천만원, " + side + "이다."):
                self.check(source, "투자액은 350000000원이다.")
                self.check(source, "지원액은 350000000원이다.", False)
        for note in ("부가세는 별도", "금액은 세전", "이 금액은 세전이다", "내부 승인 전", "단, 세전 기준 잠정치"):
            self.check("투자액은 3억5천만원, " + note + ".", "투자액은 350000000원이다.", False)

    def test_period(self):
        for comma in (",", ", "):
            source = f"투자액은 2024년 3억원{comma}2025년 4억원이다."
            for year, value in ((2024, 3), (2025, 4)):
                self.check(source, f"투자액은 {year}년 {value}00000000원이다.")
                self.check(source, f"투자액은 {year}년 {7-value}00000000원이다.", False)
