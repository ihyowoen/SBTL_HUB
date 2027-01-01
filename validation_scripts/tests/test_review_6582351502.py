"""Regression pairs for review 6582351502, both 0.6 entrypoints."""
import unittest

from validation_scripts.tests.test_content_semantic_atoms import binding, chain_for, full, local


class Review6582351502(unittest.TestCase):
    def check_pair(self, source, claim, valid, sub=None):
        with self.subTest(source=source, claim=claim, sub=sub):
            chain = chain_for("", claim, source)
            if sub:
                for rows in chain.values():
                    for row in rows:
                        row["sub"] = sub
            if valid:
                self.assertFalse(local(chain))
                full(chain)
            else:
                self.assertTrue(local(chain))
                with self.assertRaises(binding.Blocked):
                    full(chain)

    def test_recurring_amount(self):
        for prefix in ("매주", "매분기", "매 분기", "격주", "매월", "매일"):
            source = f"투자액은 {prefix} 3억5천만원이다."
            self.check_pair(source, "투자액은 350000000원이다.", False)
            self.check_pair(source, f"투자액은 {prefix} 350000000원이다.", True)
        self.check_pair("투자액은 매주 3억5천만원이다.", "투자액은 매분기 350000000원이다.", False)

    def test_metric_extraction(self):
        for join in (" 및 ", ", ", " 그리고 "):
            source = "매출액은 20억원" + join + "영업이익은 5억원이다."
            for label, ok, bad in (("매출액은", 20, 5), ("영업이익은", 5, 20)):
                self.check_pair(source, f"{label} {ok}억원이다.", True)
                self.check_pair(source, f"{label} {bad}억원이다.", False)
        self.check_pair("매출액은 최대 20억원 및 영업이익은 5억원이다.", "매출액은 20억원이다.", False)

        self.check_pair("매주 매출액은 20억원 및 영업이익은 5억원이다.", "영업이익은 5억원이다.", False)

    def test_unrelated_field_does_not_select_rendering(self):
        source = "Alpha project. The rated output is 83 MW."
        ko = "Alpha project. 정격 출력은 83 MW이다."
        self.check_pair(source, "The rated output is 83 MW.", True, ko)
        self.check_pair(source, "The rated output is 84 MW.", False, ko)
        self.check_pair(source, ko, True, source)
