"""Independent contrasts for modality, corrective focus and mass basis."""
from itertools import product
import unittest

from validation_scripts.tests.test_ko_operator_matrix import decisions


class EvidenceScopeTests(unittest.TestCase):
    def check(self, source, claim, valid):
        with self.subTest(source=source, claim=claim):
            self.assertEqual(decisions(source, claim), dict(full=valid, local=valid))

    def test_modality(self):
        for ending in ("이 될 것이다", "이 될것이다", "일 것이다", "이 되겠다",
                       "이 될 수 있다", "일 수도 있다", "이 될 듯하다", "이 될 거다",
                       "이 될지도 모른다", "이 될 것으로 보인다"):
            source = f"투자액은 3억5천만원{ending}."
            self.check(source, f"투자액은 350000000원{ending}.", True)
            self.check(source, "투자액은 350000000원이다.", False)
        self.check("투자액은 3억원이 될 것이다.", "투자액은 3억원이 될 수 있다.", False)

    def test_corrections(self):
        for link, (old, new) in product(
            ("이 아니라 ", "이 아닌 ", "이 아니라, ", " 아닌 "),
            (("3억원", "4억원"), ("3억5천만원", "4억5천만원"), ("30톤", "40톤")),
        ):
            label = "생산량은" if old.endswith("톤") else "투자액은"
            source = f"{label} {old}{link}{new}이다."
            self.check(source, f"{label} {new}이다.", True)
            self.check(source, f"{label} {old}이다.", False)
            self.check(source, f"{label} {new}이 아니다.", False)
            self.check(source, f"{label} {old}이 아니다.", True)
        for end in ("이 될 것이다", " 미만이다", "이 아니다", "일 수도 있다"):
            self.check(f"투자액은 3억원이 아니라 4억원{end}.", "투자액은 4억원이다.", False)

    def test_lce(self):
        for amount, letters in product(("45000t", "45000톤", "4만5천t", "4만5천톤"),
                                       product("Ll", "Cc", "Ee")):
            source = f"생산능력은 {amount} {''.join(letters)}이다."
            self.check(source, "생산능력은 45000t lce이다.", True)
            self.check(source, "생산능력은 45000t이다.", False)
            self.check("생산능력은 45000t이다.", source, False)
