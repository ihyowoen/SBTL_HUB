"""Modifiers must stay with their own labeled, qualified amount."""
from itertools import product
import unittest

from validation_scripts.tests.test_ko_operator_matrix import decisions


class NestedLimitReview(unittest.TestCase):
    def test_limit_ownership(self):
        for (outer, other), wrap in product(
            (("최대", "최소"), ("최소", "최대"), ("상한", "하한")),
            ("-(약 {})", "+（대략 {}）", "-[약 -({})]", "-(약 (거의 {}))",
             "(약 {})", "-({} 가량)", "-(약 {} 정도)"),
        ):
            amount = wrap.format("3억5천만원")
            source = f"투자액은 {outer} {amount} 및 지원액은 {other} {amount}이다."
            for limit in (outer, other):
                claim = f"투자액은 {limit} {wrap.format('350000000원')}이다."
                with self.subTest(source=source, claim=claim):
                    self.assertEqual(decisions(source, claim),
                                     dict(full=limit == outer, local=limit == outer))
