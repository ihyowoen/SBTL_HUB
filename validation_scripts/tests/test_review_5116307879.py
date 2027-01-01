"""Presentation prefixes must not change facility ownership or erase signs."""
from itertools import product
import unittest

from validation_scripts.content_enrichment_core import _normalize_text
from validation_scripts.tests.test_ko_operator_matrix import decisions


class FacilityListTests(unittest.TestCase):
    def check(self, source, claim, valid):
        with self.subTest(source=source, claim=claim):
            self.assertEqual(decisions(source, claim), dict(full=valid, local=valid))

    def test_list_ownership(self):
        for facility, marker in product(
            ("공장", "발전소", "사업장", "저장소", "설비"),
            ("- ", "  -\t", "+ ", "* ", "> ", "설명이다.\n- "),
        ):
            particle = "은" if facility.endswith("장") else "는"
            claim = f"동부 {facility}{particle} 63 MW이다."
            self.check(marker + claim, claim, True)
            self.check(marker + claim, claim.replace("동부", "서부"), False)

    def test_adjacent_facilities(self):
        for facility, end, marker in product(
            ("공장은", "사업장은", "설비는", "저장소는", "발전소는"),
            (".\n", "\n", "\r\n"), ("- ", "  -\t", "+ ", "> ", "* "),
        ):
            source = f"{marker}동부 {facility} 63 MW이다{end}{marker}서부 {facility} 42 MW이다."
            for name, value in product(("동부", "서부"), (63, 42)):
                self.check(source, f"{name} {facility} {value} MW이다.",
                           (name == "동부") == (value == 63))
        self.check("- 동부 공장은 최대 63 MW이다\n- 서부 공장은 42 MW이다.",
                   "동부 공장은 63 MW이다.", False)

    def test_identifiers_and_signs(self):
        self.assertEqual(_normalize_text("2\n* 3 MW"), "2 * 3 MW")
        claim = "A-1 공장은 63 MW이다."
        self.check("- " + claim, claim, True)
        self.check("- " + claim, claim.replace("A-1", "A-2"), False)
        self.check("-동부 공장은 63 MW이다.", "동부 공장은 63 MW이다.", False)
        for sign, space in product(("-", "+", ">"), ("", " ")):
            signed = sign + space + "63 MW이다."
            self.check(signed, "63 MW이다.", False)
            self.check("63 MW이다.", signed, False)
            for amount in ("63", "₩63", "USD 63", "**63**", ".5"):
                with self.subTest(sign=sign, space=space, amount=amount):
                    self.assertEqual(_normalize_text(sign + space + amount),
                                     sign + space + amount.strip("*"))
