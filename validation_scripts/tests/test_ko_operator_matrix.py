"""Independent examples. Run as a module for exhaustive directed comparisons."""
from collections import Counter
import json
import unittest
from itertools import permutations, product

from validation_scripts.tests.test_content_semantic_atoms import binding, chain_for, full, local


# Expected meanings are assigned here, never derived from parser output.
FORMS = {
    "exact": ("{}이다",),
    "lt": ("{} 미만이다", "{}보다 적다", "{}보다 낮다", "{}에 못 미친다",
           "{}에 미달한다", "{}보다 작다", "{}을 밑돈다"),
    "gt": ("{} 초과이다", "{}보다 많다", "{}보다 높다", "{}보다 크다",
           "{}을 넘는다", "{}을 웃돈다"),
    "le": ("{} 이하이다", "최대 {}이다", "{}을 넘지 않는다", "{}보다 많지 않다"),
    "ge": ("{} 이상이다", "최소 {}이다", "{}보다 적지 않다", "적어도 {}이다"),
    "approx": ("약 {}이다", "대략 {}이다", "{} 정도이다", "{} 안팎이다"),
    "negated": ("{}이 아니다", "{}이 아니었다"),
    "unpaid": ("{}을 지급하지 않았다", "{}을 지급하지 않는다"),
    "paid": ("{}을 지급했다",),
    "denied": ("{}이라는 보도를 부인했다",),
    "approval": ("승인을 받으면 투자액은 {}이다", "승인 시 투자액은 {}이다",
                 "승인될 경우, 투자액은 {}이다", "승인을 조건으로 투자액은 {}이다"),
    "no_approval": ("승인을 받지 못하면 투자액은 {}이다", "미승인 시 투자액은 {}이다"),
    "funding": ("자금을 확보하면 투자액은 {}이다", "자금 확보 시 투자액은 {}이다"),
    "unless": ("허가가 없는 한 투자액은 {}이다",),
    "interval": ("{}에서 6억원 사이이다", "{} 내지 6억원이다", "{}부터 6억원까지이다"),
    "choice": ("{} 또는 6억원이다", "{} 혹은 6억원이다"),
    "fraction": ("{}의 절반이다", "{}의 50%이다"),
    "repeat": ("매주 {}이다", "매월 {}이다"),
}
AMOUNTS = (("3억5천만원", "350000000원"), ("7천만원", "70000000원"))


def render(form, amount):
    return ("" if "투자액은" in form else "투자액은 ") + form.format(amount) + "."


def decisions(source, claim):
    def fresh():
        dims = ("quantitative_anchor",)
        if "보도" in claim:
            dims += ("boundary_or_uncertainty",)
        return chain_for("", claim, source, dims)
    try:
        full(fresh())
        passed = True
    except binding.Blocked:
        passed = False
    return {"full": passed, "local": not local(fresh())}


def cases(exhaustive):
    for raw, normalized in AMOUNTS:
        for group, forms in FORMS.items():
            for form in forms:
                source = render(form, raw)
                yield group, form, form, True, source, render(form, normalized)
                for other, alternatives in FORMS.items():
                    if group == other or (not exhaustive and other != "exact"):
                        continue
                    for alt in alternatives:
                        yield group, form, alt, False, source, render(alt, normalized)


def interaction_cases():
    for raw, norm in AMOUNTS:
        for family in ("lt", "gt", "le", "ge"):
            # Explicit predicates only. A stated program cap is not
            # automatically the same claim as a bound on a realized amount.
            forms = [f for f in FORMS[family] if f.startswith("{}")]
            for a, b in permutations(forms, 2):
                yield True, render(a, raw), render(b, norm)

        for event, op in product(("승인 시", "허가를 받으면", "계약이 체결될 경우,"),
                                 ("미만", "이하", "이상", "초과")):
            source = f"{event} 투자액은 {raw} {op}이다."
            yield True, source, source.replace(raw, norm)
            yield False, source, f"투자액은 {norm} {op}이다."
            yield False, source, f"{event} 투자액은 {norm}이다."
            yield False, source, f"자금 확보 시 투자액은 {norm} {op}이다."
            for other in ("미만", "이하", "이상", "초과"):
                if other != op:
                    yield False, source, f"{event} 투자액은 {norm} {other}이다."

    for first, second in permutations(("미만", "이하", "이상", "초과"), 2):
        source = f"매출액은 3억원 {first}이고 영업이익은 2억원 {second}이다."
        yield True, source, source
        yield False, source, f"매출액은 3억원 {second}이고 영업이익은 2억원 {first}이다."
        yield False, source, f"매출액은 2억원 {first}이고 영업이익은 3억원 {second}이다."


class KoreanOperatorMatrix(unittest.TestCase):
    def test_interactions_and_equivalent_comparisons(self):
        for valid, source, claim in interaction_cases():
            with self.subTest(source=source, claim=claim):
                self.assertEqual(decisions(source, claim), {"full": valid, "local": valid})

    def test_preservation_and_erasure(self):
        for _, form, alt, valid, source, claim in cases(False):
            with self.subTest(source=source, claim=claim):
                self.assertEqual(decisions(source, claim), {"full": valid, "local": valid})


if __name__ == "__main__":
    counts, errors = Counter(), []
    for group, form, alt, valid, source, claim in cases(True):
        for path, actual in decisions(source, claim).items():
            counts[path + (" valid" if valid else " invalid") + (" pass" if actual else " block")] += 1
            if actual != valid:
                errors.append([path, group, source, claim])
    print(json.dumps(dict(counts)))
    for error in errors:
        print(json.dumps(error, ensure_ascii=False))
    checked = Counter()
    for valid, source, claim in interaction_cases():
        for path, actual in decisions(source, claim).items():
            checked[path + (" valid" if valid else " invalid") + (" pass" if actual else " block")] += 1
            if actual != valid:
                errors.append([path, source, claim])
                print(json.dumps(errors[-1], ensure_ascii=False))
    print(json.dumps(dict(checked)))
    raise SystemExit(bool(errors))
