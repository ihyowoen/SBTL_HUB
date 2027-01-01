"""Evidence semantics must survive script changes and arithmetic operators."""
import unittest

from validation_scripts.tests.test_ko_operator_matrix import decisions


class EvidenceScopeTests(unittest.TestCase):
    def check(self, source, claim, valid):
        with self.subTest(source=source, claim=claim):
            self.assertEqual(decisions(source, claim), dict(full=valid, local=valid))

    def test_korean_qualifiers_survive_latin_rendering(self):
        for phrase in ("매주 {}", "매분기 {}", "{}의 절반", "{}의 50%", "{} 미만",
                       "{}보다 적다", "{}에 못 미친다", "최대 {}", "대략 {}",
                       "{}이 아니다", "승인 시 {}", "{} 또는 4억원", "{}∼4억원"):
            source = "투자액은 " + phrase.format("3억5천만원") + "."
            for claim in ("350000000 KRW", "KRW 350000000", "350000000원"):
                self.check(source, claim, False)
        self.check("투자액은 3억5천만원이다.", "350000000 KRW", True)
        self.check("매주 3억5천만원이다. 투자액은 4억원이다.", "400000000 KRW", True)

    def test_arithmetic_operands(self):
        for op in ("×", "*", "÷", "∗", "＊", "✕", "⋅", "／", "∕", "x", "X"):
            for gap in ("", " "):
                link = gap + op + gap
                for expr in ("3억5천만원" + link + "2", "2" + link + "3억5천만원"):
                    for claim in ("투자액은 350000000원이다.", "350000000 KRW"):
                        self.check("투자액은 " + expr + "이다.", claim, False)

    def test_intact_expression_and_mutations(self):
        for op in ("×", "*", "÷"):
            quote = f"투자액은 3억5천만원 {op} 2이다."
            self.check(quote, quote, True)
            self.check(quote, f"투자액은 350000000원 {op} 2이다.", True)
            self.check(quote, "2", False)
            self.check(quote, f"투자액은 350000000원 {op} 3이다.", False)
        self.check("투자액은 3억5천만원 × 2이다.", "투자액은 3억5천만원 ÷ 2이다.", False)
        self.check("350000000 KRW × 2", "350000000 KRW", False)
        self.check("투자액은 3억5천만원 × 2이다. 매출액은 4억원이다.", "매출액은 4억원이다.", True)

    def test_storage_specification(self):
        for value in ("10 MW", "40 MWh"):
            self.check("10 MW / 40 MWh", value, True)
        self.check("10 MW / 40 MWh", "40 MW", False)
