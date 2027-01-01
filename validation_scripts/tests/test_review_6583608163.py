"""Occurrence-level controls for review 6583608163."""
from itertools import product
import unittest

from validation_scripts import claim_fact_binding as facts
from validation_scripts.tests.test_content_field_grounding_contract import fixture, mutate_sources, bound
from validation_scripts.tests.test_content_semantic_atoms import local, binding
from validation_scripts.tests.test_ko_operator_matrix import decisions


class BoundOccurrences(unittest.TestCase):
    def check(self, source, claim, valid):
        with self.subTest(source=source, claim=claim):
            self.assertEqual(decisions(source, claim), dict(full=valid, local=valid))

    def test_same_value_limits(self):
        for link in (" 및 ", " 그리고 ", ", "):
            quote = f"투자액은 최대 3억원{link}지원액은 최소 3억원이다."
            for label, limit in product(("투자액", "지원액"), ("최대", "최소")):
                self.check(quote, f"{label}은 {limit} 3억원이다.",
                           (label == "투자액") == (limit == "최대"))
            self.check(quote, "지원액은 최소 3억원 및 투자액은 최대 3억원이다.", True)
            self.check(quote, "지원액은 최대 3억원 및 투자액은 최소 3억원이다.", False)

    def test_shared_budget(self):
        for first, second in product((2024, 2025), repeat=2):
            chain = fixture(duplicate=True)
            quote = "투자액은 2024년 3억5천만원 및 2025년 3억5천만원이다."
            mutate_sources(chain, lambda sources: sources[0].update(source_quote=quote))
            for stage in ("C", "0.4", "0.5"):
                chain[stage][0].update(fact="", sub="")
            chain["0.6"][0].update(fact=f"투자액은 {first}년 350000000원이다.",
                                  sub=f"{second}년 투자액은 350000000원이다.")
            with self.subTest(first=first, second=second):
                if first == second:
                    with self.assertRaisesRegex(binding.Blocked, "distinct matching"):
                        bound(chain)
                    self.assertEqual(local(chain)[0]["rule_id"], "C06.GROUNDING.FIELD_IDENTITY")
                else:
                    bound(chain)
                    self.assertFalse(local(chain))

    def test_flexible_source_assignment(self):
        self.assertIsNone(facts._assign([[1, 2], [1, 3], [1, 3]]))
        self.assertIsNotNone(facts._assign([[1, 2], [1, 2], [1, 2]]))

    def test_parenthesized_multiplier(self):
        for op, multiplier in product("xXｘＸ", ("(2)", " ( 2 )", "（2）", "(-2)")):
            quote = f"투자액은 3억5천만원 {op}{multiplier}이다."
            self.check(quote, quote, True)
            self.check(quote, "투자액은 350000000원이다.", False)

    def test_inherited_topic(self):
        quote = "투자액은 2024년 3억원 및 2025년 4억원이다."
        for link in ("이고", "이며"):
            self.check(quote, f"투자액은 2024년 3억원{link} 2025년 4억원이다.", True)
            self.check(quote, f"투자액은 2024년 4억원{link} 2025년 3억원이다.", False)
            self.check(quote, f"투자액은 2024년 3억원{link} 지원액은 2025년 4억원이다.", False)
        self.check(quote, "2025년 4억원이다.", False)

    def test_list_items_and_soft_wrap(self):
        for bullet, gap in product(("- ", "+ ", "* "), (" ", "\n  ", "\r\n  ")):
            quote = f"{bullet}매출액은 20억원\n{bullet}영업이익은{gap}5억원"
            self.check(quote, "영업이익은 5억원이다.", True)
            self.check(quote, "매출액은 5억원이다.", False)
