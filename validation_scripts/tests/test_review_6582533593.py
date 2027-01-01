"""Paired checks for Korean transitions, fraction bases, and facility markup."""
import unittest

from validation_scripts.tests.test_content_semantic_atoms import binding, chain_for, full, local


class Review6582533593(unittest.TestCase):
    def check(self, source, claim, valid):
        for runner in (full, local):
            with self.subTest(path=runner.__name__, source=source, claim=claim):
                chain = chain_for("", claim, source)
                if runner is local:
                    self.assertEqual(not local(chain), valid)
                elif valid:
                    full(chain)
                else:
                    with self.assertRaises(binding.Blocked):
                        full(chain)

    def test_completed_change(self):
        for old, new, verb in ((3, 4, "늘었다"), (5, 4, "줄었다"),
                               (2, 4, "증가했다"), (6, 4, "감소했다")):
            source = f"투자액은 {old}억원에서 {new}억원으로 {verb}."
            self.check(source, "투자액은 4억원이다.", True)
            self.check(source, f"투자액은 {old}억원이다.", False)
            self.check(source, source, True)
        for tail in ("사이이다", "으로 늘어날 예정이다", "으로 늘지 않았다",
                     "으로 줄었다", "으로 늘었다는 주장을 부인했다"):
            self.check(f"투자액은 3억원에서 4억원{tail}.", "투자액은 4억원이다.", False)

    def test_fractions(self):
        for suffix in ("의 절반", "의 반", "의 3분의 1", "의 50%", "의 일부", "의 두 배",
                       "의 약 절반", " 중 절반", "의 1/2", "의 **절반**"):
            source = f"투자액은 3억5천만원{suffix}이다."
            self.check(source, "투자액은 350000000원이다.", False)
            self.check(source, f"투자액은 350000000원{suffix}이다.", True)
        self.check("투자액은 3억5천만원의 절반이다.", "투자액은 350000000원의 두 배이다.", False)

    def test_facility_markup(self):
        for name in ("**동부** 공장", "동부 **공장**", "__동부__ 공장",
                     "동부 <strong>공장</strong>", "또한 **동부** 공장"):
            source = f"{name}은 63 MW이다."
            self.check(source, "동부 공장은 63 MW이다.", True)
            self.check(source, "서부 공장은 63 MW이다.", False)
            self.check(source, "동부 공장은 36 MW이다.", False)
