"""A grouped difference or interval cannot authorize either endpoint alone."""
from itertools import product
import unittest

from validation_scripts.tests.test_ko_operator_matrix import decisions


class GroupedDifferenceReview(unittest.TestCase):
    def check(self, source, claim, expected):
        with self.subTest(source=source, claim=claim):
            self.assertEqual(decisions(f"투자액은 {source}이다.", f"투자액은 {claim}이다."),
                             dict(full=expected, local=expected))

    def test_grouped_endpoints(self):
        for op, wrap in product("-−－﹣–—~∼～…", ("({})", "[（{}）]")):
            source = f"{wrap.format('3억5천만원')} {op} {wrap.format('7천만원')}"
            converted = f"{wrap.format('350000000원')} {op} {wrap.format('70000000원')}"
            self.check(source, "350000000원", False)
            self.check(source, "70000000원", False)
            self.check(source, converted, True)
            self.check(source, converted.replace(op, "+"), False)

    def test_single_group_and_order(self):
        for op in "-−－﹣":
            self.check(f"(3억5천만원) {op} 7천만원", "350000000원", False)
            self.check(f"(3억5천만원) {op} (7천만원)", f"(70000000원) {op} (350000000원)", False)
            self.check(f"(3억5천만원) {op} (7천만원)", "(350000000원) - (70000000원)", True)
