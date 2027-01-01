"""Check modifier ownership and signed interval scope in both paths."""
from itertools import product
import unittest

from validation_scripts.tests.test_ko_operator_matrix import decisions


class SignedWrapperReview(unittest.TestCase):
    def check(self, source, claim, expected):
        with self.subTest(source=source, claim=claim):
            self.assertEqual(decisions(f"투자액은 {source}이다.", f"투자액은 {claim}이다."),
                             dict(full=expected, local=expected))

    def test_outer_modifier(self):
        for marker, wrap in product(("약", "거의", "대략", "최대", "최소"),
                                    ("-({})", "−（{}）", "+[-({})]", "-(-({}))")):
            source = f"{marker} {wrap.format('3억5천만원')}"
            claim = wrap.format("350000000원")
            self.check(source, claim, False)
            self.check(source, f"{marker} {claim}", True)

    def test_limit_ownership(self):
        for a, b in (("최대", "최소"), ("최소", "최대"), ("약", "거의")):
            source = f"{a} -(3억5천만원) 및 지원액은 {b} -(3억5천만원)"
            self.check(source, f"{b} -(350000000원)", False)

    def test_scope(self):
        for op, sign in product("~∼～…–", ("-", "−", "+")):
            source = f"-(3억5천만원) {op} {sign}(7천만원)"
            self.check(source, f"-(350000000원 {op} {sign}(70000000원))", False)
            self.check(source, f"-(350000000원) {op} {sign}(70000000원)", True)
