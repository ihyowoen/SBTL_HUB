"""Regression pairs for signed intervals and modifiers outside groups."""
from itertools import product
import unittest

from validation_scripts.claim_fact_binding import facts
from validation_scripts.tests.test_ko_operator_matrix import decisions


class ScopedEndpointReview(unittest.TestCase):
    def check(self, source, claim, expected):
        with self.subTest(source=source, claim=claim):
            self.assertEqual(decisions(f"투자액은 {source}이다.", f"투자액은 {claim}이다."),
                             dict(full=expected, local=expected))

    def test_interval(self):
        for op, prefix in product("~∼～…–", ("-", "+", "약 ", "-(-", "약 -")):
            tail = ")" if prefix == "-(-" else ""
            source = f"-(3억5천만원) {op} {prefix}(7천만원){tail}"
            converted = source.replace("3억5천만원", "350000000원").replace("7천만원", "70000000원")
            self.check(source, "-(350000000원)", False)
            self.check(source, f"{prefix}(70000000원){tail}", False)
            self.check(source, converted, True)
            self.check(source, f"-(350000000원) {op} (70000000원)", False)

    def test_wrapped_modifier(self):
        for marker, wrap in product(("약", "대략", "거의", "최대", "최소"), ("({})", "[（{}）]")):
            source = f"{marker} {wrap.format('3억5천만원')}"
            self.check(source, "350000000원", False)
            self.check(source, f"{marker} 350000000원", True)
            self.assertTrue(facts("투자액은 " + source + "이다.")[0].qualifiers)
