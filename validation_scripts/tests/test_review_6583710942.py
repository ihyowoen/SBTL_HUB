"""Regression pairs for review 6583710942, checked through both 0.6 paths."""
from itertools import product
import unittest

from validation_scripts.tests.test_content_field_grounding_contract import fixture, mutate_sources, bound
from validation_scripts.tests.test_content_semantic_atoms import local, binding
from validation_scripts.tests.test_ko_operator_matrix import decisions


class GroupingReview(unittest.TestCase):
    def check(self, source, claim, expected):
        with self.subTest(source=source, claim=claim):
            self.assertEqual(decisions(source, claim), dict(full=expected, local=expected))

    def test_arithmetic(self):
        for op in ("×", "x", "*"):
            original = f"투자액은 (3억5천만원 ÷ 2) {op} 4이다."
            self.check(original, f"투자액은 (350000000원 ÷ 2) {op} 4이다.", True)
            self.check(original, f"투자액은 350000000원 ÷ (2 {op} 4)이다.", False)
            self.check(original, f"투자액은 350000000원 ÷ 2 {op} 4이다.", False)

    def test_grouped_basis(self):
        for wrap, connector in product(("({})", "（{}）", "[({})]"), ("대비", "의")):
            source = f"지원액은 {wrap.format('3억5천만원')} {connector} 20%이다."
            self.check(source, "지원액은 350000000원이다.", False)
            self.check(source, f"지원액은 350000000원 {connector} 20.0%이다.", True)
            self.check(source, f"지원액은 350000000원 {connector} 21%이다.", False)

    def test_tax(self):
        for wrap in ("({})", "（{}）", "[({})]"):
            source = f"투자액은 {wrap.format('3억5천만원')} (부가세 별도)이다."
            self.check(source, "투자액은 (350000000원) (부가세 포함)이다.", False)
            self.check(source, "투자액은 350000000원이다.", False)
            self.check(source, "투자액은 350000000원(부가세 별도)이다.", True)

    def test_equivalent_percent(self):
        source = "지원액은 3억5천만원 대비 20%이다."
        for pct in ("20.0", "20.00", "20.01"):
            self.check(source, f"지원액은 350000000원 대비 {pct}%이다.", pct != "20.01")

        for raw, normalized in (("1,200%", "1200.0%"), ("20퍼센트", "20.0퍼센트")):
            quote = f"지원액은 (3억5천만원) 대비 {raw}이다."
            self.check(quote, f"지원액은 350000000원 대비 {normalized}이다.", True)
            self.check(quote, "지원액은 350000000원이다.", False)

    def test_markup(self):
        for style in ("**{}**", "[{}](https://example.org)", "__{}__", "<b>{}</b>", "`{}`"):
            source = f"- {style.format('매출액')}은 20억원\n- {style.format('영업이익')}은 5억원"
            self.check(source, "영업이익은 5억원이다.", True)
            self.check(source, "매출액은 5억원이다.", False)
            self.check(source, source, True)

    def test_recurrence(self):
        for a, b in product(("매주", "매월"), repeat=2):
            chain = fixture(duplicate=True)
            quote = "투자액은 매주 3억5천만원이다. 투자액은 매월 3억5천만원이다."
            mutate_sources(chain, lambda sources: sources[0].update(source_quote=quote))
            for stage in ("C", "0.4", "0.5"):
                chain[stage][0].update(fact="", sub="")
            chain["0.6"][0].update(fact=f"투자액은 {a} 350000000원이다.",
                                  sub=f"투자액은 {b} 350000000원입니다.")
            with self.subTest(a=a,b=b):
                if a == b:
                    with self.assertRaises(binding.Blocked):
                        bound(chain)
                    self.assertTrue(local(chain))
                else:
                    bound(chain)
                    self.assertFalse(local(chain))
