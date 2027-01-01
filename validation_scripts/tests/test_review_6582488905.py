"""Regression pairs for approximation, alternatives and facility attribution."""
import unittest

from validation_scripts.tests.test_content_semantic_atoms import binding, chain_for, full, local


class Review6582488905(unittest.TestCase):
    def check(self, quote, claim, valid):
        for runner in (full, local):
            with self.subTest(path=runner.__name__, quote=quote, claim=claim):
                chain = chain_for("", claim, quote)
                if runner is local:
                    self.assertEqual(not local(chain), valid)
                elif valid:
                    full(chain)
                else:
                    with self.assertRaises(binding.Blocked):
                        full(chain)

    def test_approximation(self):
        for template in ("{} 정도", "대략 {}", "대략적으로 {}", "{} 안팎", "약 {}"):
            source = "투자액은 " + template.format("3억5천만원") + "이다."
            self.check(source, "투자액은 350000000원이다.", False)
            self.check(source, "투자액은 " + template.format("350000000원") + "이다.", True)

    def test_alternatives(self):
        for join in (" 또는 ", " 혹은 ", " 아니면 ", " 또는\n", ", 또는 "):
            source = "투자액은 3억5천만원" + join + "4억5천만원이다."
            for value in ("350000000원", "450000000원"):
                self.check(source, f"투자액은 {value}이다.", False)
            self.check(source, "투자액은 350000000원" + join + "450000000원이다.", True)
            self.check(source, "투자액은 350000000원 내지 450000000원이다.", False)
        self.check("투자액은 3억5천만원 또는 4억5천만원씩이다.", "투자액은 350000000원이다.", False)
        self.check("투자액은 3억5천만원 또는 4억5천만원 또는 6억원이다.",
                   "투자액은 350000000원 또는 450000000원이다.", False)
        self.check("투자액은 3억5천만원, 4억5천만원 또는 6억원이다.",
                   "투자액은 350000000원이다.", False)
        self.check("투자액은 3억5천만원 또는 4억5천만원이다. 매출액은 20억원이다.",
                   "매출액은 20억원이다.", True)

    def test_introductory_markers(self):
        for intro in ("또한", "한편", "아울러", "그리고"):
            source = f"{intro} 동부 공장은 63 MW이다."
            self.check(source, "동부 공장은 63 MW이다.", True)
            self.check(source, "서부 공장은 63 MW이다.", False)
        self.check("한편 동부 제일 공장은 63 MW이다.", "제일 공장은 63 MW이다.", False)
        self.check("한편산업 동부 공장은 63 MW이다.", "동부 공장은 63 MW이다.", False)
