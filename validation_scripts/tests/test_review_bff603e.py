"""Independent controls for the seven bff603e review findings."""
from itertools import product
import unittest

from validation_scripts import content_enrichment_core as core
from validation_scripts.tests.test_ko_operator_matrix import decisions, chain_for, full, local, binding


class EvidenceBoundaryTests(unittest.TestCase):
    def check(self, quote, claim, valid):
        with self.subTest(quote=quote, claim=claim):
            self.assertEqual(decisions(quote, claim), {"local": valid, "full": valid})

    def test_wrappers(self):
        for left, right in (("(", ")"), ("（", "）"), ("[", "]")):
            for depth, sign in product((1, 2, 5), ("-", "+", ">")):
                for prefix in ("", "약 "):
                    text = sign + " " + left * depth + prefix + "3억5천만원" + right * depth
                    with self.subTest(text=text):
                        self.assertEqual(core._normalize_text(text), text)
                    self.check(text, "350000000원", False)

    def test_lists_and_operands(self):
        for heading, marker in product(("2024년 실적", "2. 주요 지표", "2025년 1분기"), "-+*"):
            quote = f"{heading}\n{marker} 매출 20억원\n{marker} 영업이익 3억원"
            self.check(quote, "매출 20억원", True)
            self.check(quote, "영업이익 3억원", True)
            self.check(quote, "매출 3억원", False)
        self.check("수익은 3억원\n- 원가\n- 수수료", "수익은 3억원이다.", False)
        self.check("수익은 3억원\n- 원가 1억원\n- 비용 1억원", "수익은 3억원이다.", False)

    def test_scope_owner(self):
        for sep in ("이다. ", ", ", "이며 "):
            for independent in ("별도 사업은 승인이 필요하다", "다른 프로젝트는 허가가 필요하다",
                                "신규 공장은 허가를 받아야 한다", "신규 공장은 착공하지 않았다", "신규 사업이 승인이 필요하다"):
                self.check("투자액은 3억5천만원" + sep + independent + ".", "투자액은 350000000원이다.", True)
            for note in ("추가 승인이 필요하다", "회사는 이사회 승인을 받아야 한다",
                         "주주총회가 승인해야 한다", "이사회가 승인해야 한다", "계약은 아직 체결되지 않았다", "집행은 보류됐다", "해당 투자는 미정이다",
                         "자금은 아직 확보되지 않았다", "이사회는 아직 의결하지 않았다"):
                self.check("투자액은 3억5천만원" + sep + note + ".", "투자액은 350000000원이다.", False)

    def test_basis_order(self):
        claim = "회사는 3억원을 지급했다."
        for basis in ("계약", "약정", "협약", "합의", "협정", "계약서", "협약서", "이사회 결의", "MOU", "사내 정관", "법", "주주총회 결정"):
            self.check(f"{basis}에 따라 {claim}", claim, True)
            self.check(f"회사는 {basis}에 따라 3억원을 지급했다.", claim, True)
        for event in ("승인 여부", "심사 결과", "환율 변동", "성과", "영업이익", "주가", "실제 판매량", "조건 충족 여부"):
            self.check(f"회사는 {event}에 따라 3억원을 지급했다.", claim, False)
        for prefix in ("세금 제외 ", "수수료를 포함한 ", "합산 ", "승인될 경우 "):
            self.check(prefix + "투자액은 3억원이다.", "투자액은 3억원이다.", False)

    def test_money(self):
        for value in ("KRW 2 billion", "KRW 2,000 million", "KRW 2000000000"):
            self.check(f"Revenue was {value}.", "매출은 20억원이다.", True)
            self.check(f"Revenue was {value}.", "매출액은 20억원이다.", True)
            self.check(f"Revenue was {value}.", "이익은 20억원이다.", False)
        for q in ("Revenue was below KRW 2 billion.", "Revenue was USD 2 billion.",
                  "Revenue was KRW 2 million.", "Revenue was not KRW 2 billion.",
                  "Estimated revenue was KRW 2 billion.", "Revenue was KRW 2 billion excluding tax."):
            self.check(q, "매출은 20억원이다.", False)
        for metric in ("가동률", "이용률"):
            self.check("Utilization was 85%.", metric + "은 85%이다.", True)
            self.check("Recovery rate was 85%.", metric + "은 85%이다.", False)

    def test_action(self):
        for source, valid in (("The board approved the acquisition.", True),
                              ("The company approved the acquisition.", False),
                              ("The board approved the plan.", False),
                              ("The board has not approved the acquisition.", False)):
            def fresh():
                return chain_for("", "이사회는 인수를 승인했다.", source, ("changed_state",))
            try:
                full(fresh())
                ok = True
            except binding.Blocked:
                ok = False
            with self.subTest(source=source):
                self.assertEqual((ok, not local(fresh())), (valid, valid))

    def test_metric_aliases(self):
        self.check("매출액: 20억원", "매출은 20억원이다.", True)
        for tail in ("의 20%", "(연결) 20억원", "도 20억원", ": 20억원"):
            self.check("매출액" + tail, "매출" + tail, True)
        self.check("총매출액: 20억원", "매출은 20억원이다.", False)
        self.check("매출액(연결) 20억원", "매출(별도) 20억원", False)
