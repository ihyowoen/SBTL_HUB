"""Paired controls for Korean claim context and bounded scale composition."""
import unittest

from validation_scripts import content_semantic_atoms as atoms
from validation_scripts import card_run_v4_binding_hardening as binding
from validation_scripts.tests.test_content_semantic_atoms import full, local, chain_for
from validation_scripts.tests.test_stage_a_bounded_candidate_routes import candidate, errors


class KoreanClaimGuards(unittest.TestCase):
    def check(self, quote, claim, allowed):
        with self.subTest(quote=quote, claim=claim, allowed=allowed):
            dims = ('quantitative_anchor',)
            if '목표' in claim:
                dims += ('boundary_or_uncertainty',)
            chain = chain_for('', claim, quote, dims)
            if allowed:
                full(chain)
                self.assertFalse(local(chain))
            else:
                with self.assertRaises(binding.Blocked):
                    full(chain)
                self.assertTrue(local(chain))

    def test_paired_bounds(self):
        for condition in ("20억원 미만이다", "최대 20억원이다", "20억원을 넘지 않는다",
                          "20억원을 초과한다", "20억원이 아니다", "20억원 미만으로 예상된다",
                          "약 20억원이다", "최소 20억원이다", "20억원대다"):
            quote = "투자액은 " + condition + "."
            self.check(quote, "투자액은 20억원이다.", False)
        for condition in ("미만", "초과", "이상", "이하"):
            quote = f"투자액은 26억원 {condition}이다."
            self.check(quote, quote, True)
            self.check(quote, "투자액은 26억원이다.", False)

    def test_claim_context(self):
        for quote, bad in (
            ("기업 46곳은 지원을 받지 않았다.", "기업 46곳은 지원을 받았다."),
            ("동부 공장은 63 MW이고 서부 공장은 57 MW이다.",
             "동부 공장은 57 MW이고 서부 공장은 63 MW이다."),
            ("공시 수치(충전량)는 75 MWh이다.", "공시 수치(방전량)는 75 MWh이다."),
            ("설비 용량은 62 GWh 목표이다.", "설비 용량은 62 GWh이다."),
            ("생산량은 37톤이다.", "생산량은 37대이다."),
            ("출하량은 73대분이다.", "출하량은 73대이다."),
            ("투자액은 5천억원대이다.", "투자액은 500000000000원이다."),
            ("지원액은 61억원이다.", "지원액은 61억원이 아니다."),
        ):
            self.check(quote, bad, False)

    def test_industry_amounts(self):
        for raw, exact, fragment in (
            ("1만2천톤", "12000톤", "2톤"), ("990만6천대", "9906000대", "6대"),
            ("3만8천톤", "38000톤", "8톤"), ("4만5천t", "45000t", "5t"),
            ("2만9천대분", "29000대분", "9대분"),
            ("3억6500만달러", "365000000달러", "65000000달러"),
            ("3억500만즈워티", "305000000즈워티", "5000000즈워티"),
            ("3억5천만원", "350000000원", "300000000원"),
            ("1조2천억원", "1200000000000원", "200000000000원"),
        ):
            with self.subTest(raw=raw):
                q, = atoms.quantitative_observations(raw)
                self.assertEqual((q.start, q.end, q.raw), (0, len(raw), raw))
                self.assertEqual(atoms.quantitative_signals(exact), (q.signal,))
                quote = f"규모는 {raw}이다."
                self.check(quote, quote, True)
                self.check(quote, f"규모는 {exact}이다.", True)
                self.check(quote, f"규모는 {fragment}이다.", False)

    def test_lce_basis_and_period_survive(self):
        quote = "생산능력은 연 4만5천t LCE 목표이다."
        self.check(quote, quote, True)
        self.check(quote, quote.replace(" LCE", ""), False)
        self.check(quote, quote.replace("연 ", ""), False)
        self.assertEqual(atoms.quantitative_signals("4만5천t LCE"), ("45000 t_lce",))
        self.assertEqual(atoms.quantitative_signals("45000t LCE"), ("45000 t_lce",))

    def test_restricted_projection(self):
        self.check("The rated output is 83 MW.", "정격 출력은 83 MW이다.", True)
        self.check("The rated output is 83 MW.", "정격 출력은 84 MW이다.", False)
        self.check("The rated output is at most 83 MW.", "정격 출력은 83 MW이다.", False)
        row = "해솔 2025년 자기자본 대비(%) 8.43"
        claim = "해솔 2025년 자기자본 대비 8.43%이다."
        self.check(row, claim, True)
        for part, other in (("해솔", "다온"), ("2025", "2024"), ("자기자본", "매출액")):
            self.check(row, claim.replace(part, other), False)
        self.check(row, "8.43%이다.", False)

    def test_repair_categories(self):
        from validation_scripts.content_enrichment_core import ContractIssue
        for rule, disposition in (
            ("C06.KO.FACT_CONTRADICTION", "FACT_CONTRADICTION"),
            ("C06.KO.EDITORIAL_REVIEW", "EDITORIAL_REVIEW"),
            ("C06.QUANTITY.UNSUPPORTED", "PARSER_UNSUPPORTED"),
            ("C06.GROUNDING.OCCURRENCES", "EVIDENCE_MISSING"),
            ("C06.GROUNDING.FIELD_REFS.TYPE", "STRUCTURAL_ERROR"),
        ):
            issue = ContractIssue(rule, "fact", "", "", "")
            self.assertEqual(issue.as_finding("test")["disposition"], disposition)

    def test_pending_route_contradictions(self):
        item = candidate()
        self.assertFalse(errors(item))
        item["execution_credibility_gate"]["anchor_strength"] = "strong"
        self.assertTrue(errors(item))
        item = candidate()
        for k in ("execution_credibility_gate", "independent_cardability_gate", "related_prepass"):
            item[k]["status"] = "FAIL"
        self.assertTrue(errors(item))
