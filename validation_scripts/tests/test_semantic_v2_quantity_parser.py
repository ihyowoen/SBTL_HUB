"""Independent golden and adversarial tests for the V2 quantity-expression parser."""
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import unittest

from validation_scripts.semantic_v2.models import Expression, ExpressionKind, Quantity, SourceSpan
from validation_scripts.semantic_v2.quantity_parser import (
    QuantityParseStatus,
    parse_quantity_expression,
)


FIXTURE = Path(__file__).parents[1] / "semantic_v2" / "fixtures" / "quantity_expression_goldens.json"


def parse(text, *, offset=0, accounting_context=False, quote_id=None):
    full_source = ("x" * offset) + text
    span = SourceSpan(
        source_id="quantity-test-source",
        version_id="quantity-test-v1",
        source_sha256=sha256(full_source.encode("utf-8")).hexdigest(),
        start=offset,
        end=offset + len(text),
        language="ko",
        block_id="b-quantity",
        quote_id=quote_id,
    )
    return parse_quantity_expression(text, source_span=span, accounting_context=accounting_context)


def quantity(node):
    if isinstance(node, Quantity):
        return node
    if isinstance(node, Expression):
        if node.kind is ExpressionKind.SCALAR and len(node.children) == 1:
            return quantity(node.children[0])
        if node.kind is ExpressionKind.ADJUSTMENT and len(node.children) == 1:
            return quantity(node.children[0])
    return None


def scalar(node):
    result = quantity(node)
    return None if result is None else result.decimal_string


class QuantityExpressionParserTests(unittest.TestCase):
    def test_independent_scalar_golden_fixture(self):
        cases = json.loads(FIXTURE.read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(cases), 15)
        for case in cases:
            with self.subTest(text=case["text"]):
                result = parse(case["text"])
                self.assertEqual(result.status.value, case["status"])
                self.assertEqual(result.expression.kind.value, case["kind"])
                self.assertEqual(scalar(result.expression), case["scalar"])
                item = quantity(result.expression)
                self.assertEqual(item.unit, case["unit"])
                self.assertEqual(item.currency, case["currency"])
                self.assertEqual(item.dimension, case["dimension"])
                self.assertIsInstance(item.decimal_string, str)

    def test_zero_values_are_not_replaced_by_implicit_one_coefficients(self):
        self.assertEqual(scalar(parse("0억원").expression), "0")
        self.assertEqual(scalar(parse("영억원").expression), "0")

    def test_invalid_korean_scale_order_fails_closed(self):
        for text in ("3백천원", "1억2조원", "3만5천만원"):
            with self.subTest(text=text):
                result = parse(text)
                self.assertEqual(result.status, QuantityParseStatus.AMBIGUOUS)
                self.assertEqual(result.expression.kind, ExpressionKind.UNPARSED)
                self.assertEqual(result.expression.children, ())

    def test_korean_compound_amounts_are_parsed_as_whole_quantities(self):
        expected = {
            "3억5천만원": "350000000",
            "3천5백만원": "35000000",
            "삼억오천만원": "350000000",
            "이천오백만원": "25000000",
            "1조2,345억6,789만1,234원": "1234567891234",
            "3억 5천만 원": "350000000",
            "3.5천만원": "35000000",
        }
        for text, value in expected.items():
            with self.subTest(text=text):
                result = parse(text)
                self.assertEqual(result.status, QuantityParseStatus.PARSED)
                self.assertEqual(scalar(result.expression), value)
                self.assertEqual(result.expression.kind, ExpressionKind.SCALAR)

    def test_range_inherits_only_unambiguous_shared_units_and_scales(self):
        cases = {
            "3억원~4억원": ("300000000", "400000000"),
            "3~4억원": ("300000000", "400000000"),
            "3억~4억원": ("300000000", "400000000"),
            "3억원~4억": ("300000000", "400000000"),
            "3~4천만원": ("30000000", "40000000"),
            "3천~4": ("3000", "4000"),
            "3~4천": ("3000", "4000"),
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                result = parse(text)
                self.assertEqual(result.status, QuantityParseStatus.PARSED)
                self.assertEqual(result.expression.kind, ExpressionKind.RANGE)
                self.assertEqual(tuple(scalar(x) for x in result.expression.children), expected)

    def test_ambiguous_or_mismatched_range_does_not_expose_partial_children(self):
        for text in ("3억원~4MW", "3천~4백", "3~4천5백만원"):
            with self.subTest(text=text):
                result = parse(text)
                self.assertEqual(result.status, QuantityParseStatus.AMBIGUOUS)
                self.assertEqual(result.expression.kind, ExpressionKind.UNPARSED)
                self.assertEqual(result.expression.children, ())

    def test_relative_and_absolute_uncertainty_are_distinct(self):
        relative = parse("3억원±10%")
        self.assertEqual(relative.status, QuantityParseStatus.PARSED)
        self.assertEqual(relative.expression.kind, ExpressionKind.UNCERTAINTY)
        self.assertEqual(relative.expression.uncertainty, "relative")
        self.assertEqual(scalar(relative.expression.children[0]), "300000000")
        self.assertEqual(scalar(relative.expression.children[1]), "0.1")

        absolute = parse("3억원±10만원")
        self.assertEqual(absolute.expression.kind, ExpressionKind.UNCERTAINTY)
        self.assertEqual(absolute.expression.uncertainty, "absolute")
        self.assertEqual(scalar(absolute.expression.children[1]), "100000")

        parenthetical = parse("3억원(±10%)")
        self.assertEqual(parenthetical.expression.kind, ExpressionKind.UNCERTAINTY)
        self.assertEqual(parenthetical.expression.uncertainty, "relative")

    def test_arrow_and_korean_change_phrases_create_transition_objects(self):
        for text, direction in (
            ("3억원→4억원", "unknown"),
            ("3억원→4억원 증가", "increase"),
            ("3억원에서 4억원으로 증가", "increase"),
            ("3억원에서 4억원으로 감소", "decrease"),
        ):
            with self.subTest(text=text):
                result = parse(text)
                self.assertEqual(result.status, QuantityParseStatus.PARSED)
                self.assertIsNotNone(result.transition)
                self.assertEqual(result.transition.direction, direction)
                self.assertEqual(scalar(result.transition.before), "300000000")
                self.assertEqual(scalar(result.transition.after), "400000000")
                self.assertEqual(result.expression.basis, "transition")

    def test_recurrence_is_not_collapsed_into_a_total(self):
        cases = {
            "매시간 3억원": "hourly",
            "시간당 3억원": "per_hour",
            "3억원/월": "per_month",
            "3억원/년": "per_year",
            "연 3회": "per_year",
        }
        for text, frequency in cases.items():
            with self.subTest(text=text):
                result = parse(text)
                self.assertEqual(result.status, QuantityParseStatus.PARSED)
                self.assertEqual(result.expression.kind, ExpressionKind.RECURRENCE)
                self.assertEqual(result.expression.frequency, frequency)

    def test_arithmetic_operators_and_nested_parentheses_remain_ordered(self):
        subtract = parse("3억원 - 5천만원")
        self.assertEqual(subtract.expression.kind, ExpressionKind.SUBTRACT)
        self.assertEqual(tuple(scalar(x) for x in subtract.expression.children), ("300000000", "50000000"))
        self.assertEqual(subtract.expression.operator, "-")
        self.assertEqual(subtract.expression.operator_spans[0].end - subtract.expression.operator_spans[0].start, 1)

        add = parse("3억원 + 5천만원 + 2천만원")
        self.assertEqual(add.expression.kind, ExpressionKind.ADD)
        self.assertEqual(add.expression.children[0].kind, ExpressionKind.ADD)

        grouped = parse("3억원 + (5천만원)")
        self.assertEqual(grouped.expression.kind, ExpressionKind.ADD)
        self.assertEqual(grouped.expression.children[1].basis, "grouping")

        nested = parse("3억원 * (2 + 1)")
        self.assertEqual(nested.expression.kind, ExpressionKind.MULTIPLY)
        self.assertEqual(nested.expression.children[1].basis, "grouping")
        self.assertEqual(nested.expression.children[1].children[0].kind, ExpressionKind.ADD)

    def test_repeated_amount_is_a_product_not_an_independent_fact(self):
        for text in ("3억원×2회", "3억원씩 2회", "3억원씩 2번"):
            with self.subTest(text=text):
                result = parse(text)
                self.assertEqual(result.status, QuantityParseStatus.PARSED)
                self.assertEqual(result.expression.kind, ExpressionKind.MULTIPLY)
                self.assertEqual(scalar(result.expression.children[0]), "300000000")
                self.assertEqual(scalar(result.expression.children[1]), "2")

    def test_tax_gross_net_and_deduction_context_are_preserved(self):
        included = parse("3억원(부가세 포함)")
        self.assertEqual(included.expression.kind, ExpressionKind.ADJUSTMENT)
        self.assertEqual(included.expression.basis, "tax_included")

        excluded = parse("3억원(부가세 별도)")
        self.assertEqual(excluded.status, QuantityParseStatus.PARTIAL)
        self.assertEqual(excluded.expression.basis, "tax_excluded")
        self.assertEqual(excluded.unresolved, ("tax_amount_not_stated",))

        excluded_rate = parse("3억원(부가세 10% 별도)")
        self.assertEqual(excluded_rate.status, QuantityParseStatus.PARTIAL)
        self.assertEqual(excluded_rate.expression.basis, "tax_excluded")

        excluded_amount = parse("3억원(부가세 3천만원 별도)")
        self.assertEqual(excluded_amount.status, QuantityParseStatus.PARSED)
        self.assertEqual(len(excluded_amount.expression.children), 2)
        self.assertEqual(scalar(excluded_amount.expression.children[1]), "30000000")

        included_rate = parse("3억원(부가세 10% 포함)")
        self.assertEqual(included_rate.status, QuantityParseStatus.PARSED)
        self.assertEqual(len(included_rate.expression.children), 2)

        self.assertEqual(parse("3억원(세전)").expression.basis, "gross_before_tax")
        self.assertEqual(parse("3억원(세후)").expression.basis, "net_after_tax")
        self.assertEqual(parse("총액 3억원").expression.basis, "gross_total")
        self.assertEqual(parse("공제액 5천만원").expression.basis, "deduction_amount")

    def test_partitive_percent_of_and_percentage_points_are_distinct(self):
        part = parse("3억원 중 5천만원")
        self.assertEqual(part.expression.kind, ExpressionKind.PARTITIVE)
        self.assertEqual(tuple(scalar(x) for x in part.expression.children), ("300000000", "50000000"))

        percent_of = parse("매출의 15%")
        self.assertEqual(percent_of.status, QuantityParseStatus.PARTIAL)
        self.assertEqual(percent_of.expression.kind, ExpressionKind.PERCENT_OF)
        self.assertEqual(percent_of.unresolved, ("base_quantity_not_stated",))

        explicit_base = parse("3억원의 10%")
        self.assertEqual(explicit_base.status, QuantityParseStatus.PARSED)
        self.assertEqual(explicit_base.expression.kind, ExpressionKind.PERCENT_OF)
        self.assertEqual(len(explicit_base.expression.children), 2)
        self.assertEqual(scalar(explicit_base.expression.children[0]), "300000000")
        self.assertEqual(scalar(explicit_base.expression.children[1]), "0.1")
        operator_span = explicit_base.expression.operator_spans[0]
        self.assertEqual(operator_span.start, "3억원의 10%".index("의"))
        self.assertEqual(operator_span.end, operator_span.start + 1)

        for text in ("3억원의 15%p", "3억원의 10퍼센트포인트", "매출의 15%p"):
            with self.subTest(text=text):
                invalid_percent_of = parse(text)
                self.assertEqual(invalid_percent_of.status, QuantityParseStatus.AMBIGUOUS)
                self.assertEqual(invalid_percent_of.expression.kind, ExpressionKind.UNPARSED)
                self.assertEqual(invalid_percent_of.expression.children, ())

        percent = parse("15%")
        points = parse("15%p")
        self.assertEqual(scalar(percent.expression), "0.15")
        self.assertEqual(quantity(percent.expression).dimension, "ratio")
        self.assertEqual(scalar(points.expression), "15")
        self.assertEqual(quantity(points.expression).dimension, "percentage_point")

    def test_signs_are_explicit_and_accounting_parentheses_are_contextual(self):
        negative = parse("-3억원")
        self.assertEqual(negative.expression.kind, ExpressionKind.ADJUSTMENT)
        self.assertEqual(negative.expression.sign_convention, "unary_negative")
        self.assertEqual(scalar(negative.expression), "300000000")

        positive = parse("+3억원")
        self.assertEqual(positive.expression.sign_convention, "unary_positive")

        ambiguous = parse("(3억원)")
        self.assertEqual(ambiguous.status, QuantityParseStatus.AMBIGUOUS)
        self.assertEqual(ambiguous.expression.children, ())

        accounting = parse("(3억원)", accounting_context=True)
        self.assertEqual(accounting.status, QuantityParseStatus.PARSED)
        self.assertEqual(accounting.expression.sign_convention, "accounting_negative")
        self.assertEqual(scalar(accounting.expression), "-300000000")

        huge = "123456789012345678901234567891"
        negative_range = parse(f"-{huge}~2원")
        self.assertEqual(negative_range.status, QuantityParseStatus.PARSED)
        self.assertEqual(scalar(negative_range.expression.children[0]), "-" + huge)

        huge_accounting = parse(f"({huge}원)", accounting_context=True)
        self.assertEqual(huge_accounting.status, QuantityParseStatus.PARSED)
        self.assertEqual(scalar(huge_accounting.expression), "-" + huge)

    def test_unary_sign_applies_to_its_operand_not_the_entire_sum(self):
        left_negative = parse("-3억원 + 5천만원")
        self.assertEqual(left_negative.status, QuantityParseStatus.PARSED)
        self.assertEqual(left_negative.expression.kind, ExpressionKind.ADD)
        self.assertEqual(left_negative.expression.children[0].sign_convention, "unary_negative")
        self.assertEqual(scalar(left_negative.expression.children[0]), "300000000")

        right_negative = parse("3억원 + -5천만원")
        self.assertEqual(right_negative.status, QuantityParseStatus.PARSED)
        self.assertEqual(right_negative.expression.kind, ExpressionKind.ADD)
        self.assertEqual(right_negative.expression.children[1].sign_convention, "unary_negative")
        self.assertEqual(scalar(right_negative.expression.children[1]), "50000000")

    def test_uncertainty_and_relationships_reject_incompatible_dimensions(self):
        for text in ("3억원±10%p", "3억원→4MW", "3억원에서 4MW로 증가", "3억원 중 5MW", "3억원에서 5MW를 공제"):
            with self.subTest(text=text):
                result = parse(text)
                self.assertEqual(result.status, QuantityParseStatus.AMBIGUOUS)
                self.assertEqual(result.expression.kind, ExpressionKind.UNPARSED)
                self.assertEqual(result.expression.children, ())

        percentage_point = parse("15%±1%p")
        self.assertEqual(percentage_point.status, QuantityParseStatus.PARSED)
        self.assertEqual(percentage_point.expression.uncertainty, "percentage_point")

    def test_unary_sign_is_scoped_to_its_operand_not_the_entire_sum(self):
        left_negative = parse("-3억원 + 5천만원")
        self.assertEqual(left_negative.status, QuantityParseStatus.PARSED)
        self.assertEqual(left_negative.expression.kind, ExpressionKind.ADD)
        self.assertEqual(left_negative.expression.children[0].sign_convention, "unary_negative")
        self.assertEqual(scalar(left_negative.expression.children[0]), "300000000")

        right_negative = parse("3억원 + -5천만원")
        self.assertEqual(right_negative.status, QuantityParseStatus.PARSED)
        self.assertEqual(right_negative.expression.kind, ExpressionKind.ADD)
        self.assertEqual(right_negative.expression.children[1].sign_convention, "unary_negative")
        self.assertEqual(scalar(right_negative.expression.children[1]), "50000000")

    def test_comparison_bounds_do_not_become_exact_values(self):
        lower = parse("최소 3억원")
        upper = parse("3억원 이하")
        self.assertEqual(lower.expression.kind, ExpressionKind.COMPARISON)
        self.assertEqual(lower.expression.comparator, ">=")
        self.assertEqual(upper.expression.comparator, "<=")

    def test_unrecognized_or_incompatible_compounds_fail_closed_without_partial_values(self):
        for text in ("3억원 + 5MW", "3억원 + 미상", "2025-01-01", "3억원(미확인 조건)"):
            with self.subTest(text=text):
                result = parse(text)
                self.assertIn(result.status, {QuantityParseStatus.AMBIGUOUS, QuantityParseStatus.UNPARSED})
                self.assertEqual(result.expression.kind, ExpressionKind.UNPARSED)
                self.assertEqual(result.expression.children, ())

    def test_all_tokens_and_nested_spans_keep_absolute_source_positions(self):
        text = "3억5천만원 ± 10%"
        result = parse(text, offset=7, quote_id="quote-authorized-upstream")
        self.assertEqual(result.span.start, 7)
        self.assertEqual(result.span.end, 7 + len(text))
        self.assertTrue(result.tokens)
        self.assertTrue(all(token.span.quote_id == "quote-authorized-upstream" for token in result.tokens))
        self.assertTrue(all(result.span.start <= token.span.start < token.span.end <= result.span.end for token in result.tokens))
        self.assertTrue(all(span.start >= result.span.start and span.end <= result.span.end
                            for span in result.expression.spans + result.expression.operator_spans))

    def test_source_slice_length_must_match_its_original_span(self):
        span = SourceSpan("s", "v", "a" * 64, 0, 4, "ko", "b")
        with self.assertRaises(ValueError):
            parse_quantity_expression("3억원", source_span=span)

    def test_parser_is_deterministic_and_never_serializes_floats(self):
        from validation_scripts.semantic_v2.models import to_primitive
        first = parse("3억원±10%")
        second = parse("3억원±10%")
        self.assertEqual(to_primitive(first.expression), to_primitive(second.expression))
        payload = to_primitive(first.expression)
        def walk(value):
            if isinstance(value, dict):
                for item in value.values():
                    yield from walk(item)
            elif isinstance(value, list):
                for item in value:
                    yield from walk(item)
            else:
                yield value
        self.assertFalse(any(isinstance(item, float) for item in walk(payload)))


    def test_negative_range_unit_inheritance_preserves_sign_and_wrapper(self):
        result = parse("-3~4억원")
        self.assertEqual(result.status, QuantityParseStatus.PARSED)
        self.assertEqual(result.expression.kind, ExpressionKind.RANGE)
        left, right = result.expression.children
        self.assertEqual(left.sign_convention, "unary_negative")
        self.assertEqual(scalar(left), "-300000000")
        self.assertEqual(scalar(right), "400000000")

    def test_additive_compound_scale_is_not_used_as_a_multiplicative_range_factor(self):
        result = parse("3~4천백만원")
        self.assertEqual(result.status, QuantityParseStatus.AMBIGUOUS)
        self.assertEqual(result.expression.kind, ExpressionKind.UNPARSED)
        self.assertEqual(result.expression.children, ())

    def test_partial_percentage_state_cannot_be_promoted_by_multiplication_or_tax_wrapper(self):
        multiplied = parse("매출의 15% × 2")
        self.assertEqual(multiplied.status, QuantityParseStatus.PARTIAL)
        self.assertIn("base_quantity_not_stated", multiplied.unresolved)
        self.assertEqual(multiplied.expression.kind, ExpressionKind.MULTIPLY)
        wrapped = parse("매출의 15%(부가세 포함)")
        self.assertEqual(wrapped.status, QuantityParseStatus.PARTIAL)
        self.assertIn("base_quantity_not_stated", wrapped.unresolved)

    def test_tax_component_must_be_monetary_and_match_base_currency(self):
        for text in ("3억원(부가세 5MW 포함)", "3억원(부가세 3만달러 별도)", "3GWh(부가세 10% 포함)"):
            with self.subTest(text=text):
                result = parse(text)
                self.assertEqual(result.status, QuantityParseStatus.AMBIGUOUS)
                self.assertEqual(result.expression.kind, ExpressionKind.UNPARSED)
                self.assertEqual(result.expression.children, ())

    def test_tax_annotation_must_be_fully_consumed_and_label_span_is_exact(self):
        unknown = parse("3억원(부가세 포함 미확인)")
        self.assertEqual(unknown.status, QuantityParseStatus.AMBIGUOUS)
        self.assertEqual(unknown.expression.kind, ExpressionKind.UNPARSED)
        result = parse("3억원(10% 부가세 포함)")
        self.assertEqual(result.status, QuantityParseStatus.PARSED)
        span = result.expression.operator_spans[0]
        self.assertEqual(span.start, "3억원(10% 부가세 포함)".index("부가세"))
        self.assertEqual(span.end - span.start, len("부가세"))

    def test_compact_day_suffix_is_a_time_unit_not_an_adjacent_korean_digit(self):
        for text, expected in (("3일", "259200"), ("1일", "86400"), ("1.5일", "129600")):
            with self.subTest(text=text):
                result = parse(text)
                self.assertEqual(result.status, QuantityParseStatus.PARSED)
                self.assertEqual(scalar(result.expression), expected)
                self.assertEqual(quantity(result.expression).dimension, "time")
        recurring = parse("3일/월")
        self.assertEqual(recurring.status, QuantityParseStatus.PARSED)
        self.assertEqual(recurring.expression.frequency, "per_month")
        self.assertEqual(scalar(recurring.expression.children[0]), "259200")

    def test_date_and_time_of_day_like_values_are_not_duration_quantities(self):
        for text in (
            "3시", "3 월", "3월", "2024 년", "2024년",
            "2024 년~2025 년", "2024년~2025년", "2024-2025",
        ):
            with self.subTest(text=text):
                result = parse(text)
                self.assertEqual(result.status, QuantityParseStatus.AMBIGUOUS)
                self.assertEqual(result.expression.kind, ExpressionKind.UNPARSED)

    def test_unspaced_ascii_hyphen_is_held_but_spaced_subtraction_is_preserved(self):
        ambiguous = parse("3억원-4억원")
        self.assertEqual(ambiguous.status, QuantityParseStatus.AMBIGUOUS)
        self.assertEqual(parse("2024-2025").status, QuantityParseStatus.AMBIGUOUS)
        subtraction = parse("3억원 - 4억원")
        self.assertEqual(subtraction.status, QuantityParseStatus.PARSED)
        self.assertEqual(subtraction.expression.kind, ExpressionKind.SUBTRACT)

    def test_ambiguous_currency_symbols_are_not_assigned_a_currency(self):
        for text in ("3$", "3¥", "$350,000", "¥350,000"):
            with self.subTest(text=text):
                result = parse(text)
                self.assertEqual(result.status, QuantityParseStatus.AMBIGUOUS)

    def test_tax_excluded_amount_still_requires_same_currency(self):
        result = parse("3억원(부가세 3천만원 별도)")
        self.assertEqual(result.status, QuantityParseStatus.PARSED)
        self.assertEqual(result.expression.basis, "tax_excluded")
        self.assertEqual(scalar(result.expression.children[1]), "30000000")


if __name__ == "__main__":
    unittest.main()
