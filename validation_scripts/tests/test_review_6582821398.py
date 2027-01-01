"""Evidence pairs for adjusted amounts, linked actor names and object spans."""
import unittest

from validation_scripts.tests.test_content_semantic_atoms import binding, chain_for, full, local


class AdjustedAmountTests(unittest.TestCase):
    def check(self, source, claim, valid):
        dims = ("quantitative_anchor",)
        if "비용" in claim:
            dims += ("transmission_path",)
        for runner in (full, local):
            with self.subTest(path=runner.__name__, source=source, claim=claim):
                chain = chain_for("", claim, source, dims)
                if runner is local:
                    self.assertEqual(not runner(chain), valid)
                elif valid:
                    runner(chain)
                else:
                    with self.assertRaises(binding.Blocked):
                        runner(chain)

    def test_adjustment(self):
        for tail in ("에서 세금을 뺀", "에서 수수료를 차감한", "에서 비용을 공제한",
                     "에서 보조금을 제외한", "에서 세금을 제한", "에 세금을 더한",
                     "에서 2천만원을 뺀", "에서 세금을 빼지 않은",
                     "에서 세금 뺀", "에 부가세를 포함한"):
            source = f"투자액은 3억5천만원{tail} 금액이다."
            self.check(source, "투자액은 350000000원이다.", False)
            self.check(source, "350000000 KRW", False)
            self.check(source, source.replace("3억5천만원", "350000000원"), True)
        self.check("투자액은 3억5천만원에서 세금을 뺀 금액이다.",
                   "투자액은 350000000원에서 수수료를 뺀 금액이다.", False)
        self.check("투자액은 3억5천만원에서 세금을 뺀 금액이다. 매출액은 4억원이다.",
                   "매출액은 4억원이다.", True)

    def test_link_labels(self):
        for actor in ("[동부](https://example.com) 공장", "동부 [공장](https://example.org)",
                      "[**동부**](https://example.com/서부) 공장",
                      "[동부 공장](https://example.com/a-b)"):
            source = f"{actor}은 63 MW이다."
            self.check(source, "동부 공장은 63 MW이다.", True)
            self.check(source, "서부 공장은 63 MW이다.", False)
            self.check(source, "동부 공장은 36 MW이다.", False)

    def test_currency_object(self):
        for prefix in ("총 ", "총  ", "총\t", "총액 ", "추가로 "):
            source = f"기업은 {prefix}3억5천만원을 투자했다."
            claim = f"기업은 {prefix.strip()} 350000000원을 투자했다."
            self.check(source, claim, True)
            self.check(claim, source, True)
            self.check(source, claim.replace("350000000", "35000000"), False)
            self.check(source, claim.replace("원", "엔"), False)
        self.check("기업은 총 3억5천만원을 투자했다.", "기업은 순 350000000원을 투자했다.", False)
