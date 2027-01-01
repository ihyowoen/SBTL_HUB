"""Expected outcomes come from the generated facts, not validator output."""
from itertools import product, permutations
import unittest

from validation_scripts import content_enrichment_core as core
from validation_scripts.tests.test_ko_operator_matrix import decisions


class FactBindingTests(unittest.TestCase):
    def test_fact_transformations(self):
        # Same truth across surface forms, change exactly one relation per negative.
        facts = (("2024년", "350000000원"), ("2025년", "450000000원"))
        for scope, join, ending in product(
            ("투자액은", "총 투자액은", "A사 투자액은"), (" 및 ", " 그리고 ", ", "), ("이다.", "입니다.")
        ):
            def render(items, label=scope):
                return label + " " + join.join(" ".join(item) for item in items) + ending

            source = render(facts)
            for order in permutations(facts):
                swapped = ((order[0][0], order[1][1]), (order[1][0], order[0][1]))
                for claim, valid in (
                    (render(order), True), (render(swapped), False),
                    (render(order, "B사 투자액은"), False),
                    (render(order, "매출액은"), False),
                ):
                    with self.subTest(source=source, claim=claim):
                        self.assertEqual(decisions(source, claim), dict(full=valid, local=valid))

    def test_binding_is_partial_only_at_sentence_boundary(self):
        for text in (
            "투자액은 2024년 3억원 및 2024년 4억원이다",
            "투자액은 2024년 약 3억원 및 2025년 4억원이다",
            "투자액은 2024년 3억원 또는 2025년 4억원이다",
            "투자액은 2024년 3억원 및 2025년 4억원 미만이다",
            "투자액은 2024년 3억원 및 2025년 4억원을 계획했다",
            "투자액은 2024년 3억원 및 2025년 4억원 중 1억원이다",
        ):
            with self.subTest(text=text):
                self.assertFalse(core._period_contexts(text))

    def test_source_positions_survive_binding(self):
        text = "A사 투자액은 2025년 4억5천만원 및 2024년 3억5천만원이다"
        facts = core.bind_period_facts(text)
        self.assertEqual([(text[slice(*f.period_span)], text[f.value.start:f.value.end].strip())
                          for f in facts], [("2025년", "4억5천만원"), ("2024년", "3억5천만원")])

    def test_three_year_sales_with_grouped_digits(self):
        # Same layout as 2026-09-07_KR_02, isolated from the surrounding claims.
        scope = "세방리튬배터리 매출은 "
        pairs = ("2023년 1,780억원", "2024년 3,334억원", "2025년 3,301억원")
        source = scope + ", ".join(pairs) + "이다."
        for order in permutations(pairs):
            claim = scope + ", ".join(order) + "이다."
            self.assertEqual(decisions(source, claim), dict(full=True, local=True))
            wrong = claim.replace("3,334", "TEMP").replace("3,301", "3,334").replace("TEMP", "3,301")
            self.assertEqual(decisions(source, wrong), dict(full=False, local=False))
