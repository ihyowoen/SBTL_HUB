"""Check grouped operators and signed modifiers through both validators."""
from itertools import product
import unittest

from validation_scripts import korean_quantity_context as ko
from validation_scripts.tests.test_ko_operator_matrix import decisions


class GroupedOperatorReview(unittest.TestCase):
    def check(self, source, claim, expected):
        with self.subTest(source=source, claim=claim):
            self.assertEqual(decisions(f"투자액은 {source}이다.", f"투자액은 {claim}이다."),
                             dict(full=expected, local=expected))

    def test_operator_inventory(self):
        for op, wrap in product(ko._ARITHMETIC, ("({})", "[（{}）]")):
            amount = wrap.format("3억5천만원")
            self.check(f"{amount} {op} -(2)", "350000000원", False)
            self.check(f"{amount} {op} 2", "350000000원", False)

    def test_qualified_operands_on_both_sides(self):
        for op in ko._ARITHMETIC:
            for source in (f"2 {op} 약 (3억5천만원)", f"(3억5천만원) {op} -(2)",
                           f"(3억5천만원) {op} 대략 2"):
                self.check(source, "350000000원", False)
                self.check(source, source.replace("3억5천만원", "350000000원"), True)

    def test_signed_modifiers(self):
        for marker in ("약", "대략", "대략적으로", "거의", "근사치로", "최소", "최대"):
            source = f"+(-({marker} 3억5천만원))"
            self.check(source, f"{marker} 350000000원", False)
            self.check(source, f"+(+({marker} 350000000원))", False)
            self.check(source, f"+(-({marker} 350000000원))", True)
            self.check(f"({marker} 3억5천만원)", f"{marker} 350000000원", True)
