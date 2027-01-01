"""A comparison may change meaning when moved across a signed group."""
from itertools import product
import unittest

from validation_scripts.tests.test_ko_operator_matrix import decisions


class SignedComparisonReview(unittest.TestCase):
    def check(self, source, claim, expected):
        with self.subTest(source=source, claim=claim):
            self.assertEqual(decisions(f"투자액은 {source}이다.", f"투자액은 {claim}이다."),
                             dict(full=expected, local=expected))

    def test_suffix_scope(self):
        for suffix, wrap in product(("이하", "이상", "미만", "초과"),
                                    ("-({})", "−（{}）", "-[({})]", "-(-({}))")):
            # The compound-money lexer deliberately excludes bare 초과.
            amount = "350,000,000원" if suffix == "초과" else "3억5천만원"
            inside = wrap.format(f"약 {amount} {suffix}")
            outside = f"{wrap.format('약 ' + amount)} {suffix}"
            for source, moved in ((inside, outside), (outside, inside)):
                self.check(source, moved.replace(amount, "350000000원"), False)
                self.check(source, source.replace(amount, "350000000원"), True)

    def test_unsupported_compound_stays_blocked(self):
        self.check("-(약 3억5천만원 초과)", "-(약 350000000원 초과)", False)

    def test_nested_scope(self):
        self.check("-(-(약 3억5천만원) 이하)", "-(-(약 350000000원 이하))", False)
        self.check("-(-(약 3억5천만원) 이하)", "-(-(약 350000000원)) 이하", False)
        self.check("-(최대 3억5천만원)", "최대 -(350000000원)", False)
        self.check("(약 3억5천만원 이하)", "(약 350000000원) 이하", True)
