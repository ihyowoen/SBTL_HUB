"""Repeated period labels must retain their respective values."""
from itertools import permutations, product
import unittest

from validation_scripts.tests.test_ko_operator_matrix import decisions


class PeriodBindingTests(unittest.TestCase):
    def test_period_list_before_values(self):
        for labels in ("2024년과 2025년", "상반기와 하반기", "1월과 2월"):
            prefix = f"{labels} 투자액은 각각 "
            source = prefix + "3억원 및 4억원이다."
            for amounts, valid in (("3억원 및 4억원", True), ("4억원 및 3억원", False)):
                with self.subTest(labels=labels, amounts=amounts):
                    self.assertEqual(decisions(source, prefix + amounts + "이다."),
                                     dict(full=valid, local=valid))

    def test_period_value_permutations(self):
        periods = (
            ("2024년", "2025년", "2026년"),
            ("2024년 1분기", "2024년 2분기", "2024년 3분기"),
            ("1분기", "2분기", "3분기"),
            ("1월", "2월", "3월"),
            ("지난해", "올해", "내년"),
        )
        measures = (
            ("투자액은", ("3억5천만원", "4억5천만원", "5억5천만원"),
             ("350000000원", "450000000원", "550000000원")),
            ("생산량은", ("1만2천톤", "3만8천톤", "4만5천톤"),
             ("12000톤", "38000톤", "45000톤")),
        )
        for dates, (label, raw, normalized), link, size in product(
            periods, measures, (" 및 ", " 그리고 "), (2, 3),
        ):
            def sentence(values, reverse=False):
                pairs = [f"{date} {value}" for date, value in zip(dates[:size], values)]
                return label + " " + link.join(pairs[::-1] if reverse else pairs) + "이다."

            source = sentence(raw)
            expected = normalized[:size]
            for values, reverse in product(permutations(expected), (False, True)):
                claim = sentence(values, reverse)
                with self.subTest(source=source, claim=claim):
                    valid = values == expected
                    self.assertEqual(decisions(source, claim), dict(full=valid, local=valid))
