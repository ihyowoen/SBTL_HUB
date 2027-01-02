"""Fail-closed quantity and numeric-expression parser for the V2 Fact IR.

This module parses one already-located source span. It never assigns an entity,
metric, period, evidence permission, or publication decision. A failed compound
parse exposes no successfully parsed child quantities as standalone facts.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import Decimal, InvalidOperation, localcontext
from enum import Enum
import re

from .models import Expression, ExpressionKind, Quantity, SourceSpan, Transition


class QuantityParseStatus(str, Enum):
    PARSED = "PARSED"
    PARTIAL = "PARTIAL"
    AMBIGUOUS = "AMBIGUOUS"
    UNPARSED = "UNPARSED"


class QuantityTokenKind(str, Enum):
    NUMBER = "NUMBER"
    SCALE = "SCALE"
    CURRENCY = "CURRENCY"
    UNIT = "UNIT"
    PERCENT = "PERCENT"
    PERCENT_POINT = "PERCENT_POINT"
    PLUS = "PLUS"
    MINUS = "MINUS"
    MULTIPLY = "MULTIPLY"
    DIVIDE = "DIVIDE"
    RANGE = "RANGE"
    UNCERTAINTY = "UNCERTAINTY"
    ARROW = "ARROW"
    LPAREN = "LPAREN"
    RPAREN = "RPAREN"
    WORD = "WORD"
    OTHER = "OTHER"


@dataclass(frozen=True, slots=True)
class QuantityToken:
    kind: QuantityTokenKind
    raw: str
    span: SourceSpan


@dataclass(frozen=True, slots=True)
class QuantityParseResult:
    status: QuantityParseStatus
    expression: Expression
    span: SourceSpan
    tokens: tuple[QuantityToken, ...]
    unresolved: tuple[str, ...] = ()
    transition: Transition | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.status, QuantityParseStatus):
            raise TypeError("status must be QuantityParseStatus")
        if not isinstance(self.expression, Expression):
            raise TypeError("expression must be Expression")
        if not isinstance(self.span, SourceSpan):
            raise TypeError("span must be SourceSpan")
        if not isinstance(self.tokens, tuple) or any(not isinstance(x, QuantityToken) for x in self.tokens):
            raise TypeError("tokens must be a tuple of QuantityToken")
        if not isinstance(self.unresolved, tuple) or any(not isinstance(x, str) or not x.strip() for x in self.unresolved):
            raise ValueError("unresolved must contain non-empty strings")
        if self.status is QuantityParseStatus.PARSED:
            if self.expression.kind is ExpressionKind.UNPARSED or self.unresolved:
                raise ValueError("PARSED results cannot contain unresolved expressions")
        elif self.status is QuantityParseStatus.PARTIAL:
            if self.expression.kind is ExpressionKind.UNPARSED or not self.unresolved:
                raise ValueError("PARTIAL results require a structured expression and unresolved reason")
        else:
            if self.expression.kind is not ExpressionKind.UNPARSED or self.expression.children:
                raise ValueError("ambiguous and unparsed results must not expose partial expression trees")
        if self.transition is not None and self.status not in {QuantityParseStatus.PARSED, QuantityParseStatus.PARTIAL}:
            raise ValueError("only parsed results may carry a transition")

        def check_span(candidate: SourceSpan) -> None:
            if (
                candidate.source_id != self.span.source_id
                or candidate.version_id != self.span.version_id
                or candidate.source_sha256 != self.span.source_sha256
                or candidate.block_id != self.span.block_id
                or candidate.start < self.span.start
                or candidate.end > self.span.end
            ):
                raise ValueError("nested quantity span must belong to and remain inside the supplied source span")

        for token in self.tokens:
            check_span(token.span)

        def walk(node):
            if isinstance(node, (Expression, Quantity)):
                for item in node.spans:
                    check_span(item)
                if isinstance(node, Expression):
                    for item in node.operator_spans:
                        check_span(item)
                    for child in node.children:
                        walk(child)

        walk(self.expression)
        if self.transition is not None:
            for item in self.transition.spans:
                check_span(item)
            walk(self.transition.before)
            walk(self.transition.after)
            if self.transition.delta is not None:
                walk(self.transition.delta)

    @property
    def complete(self) -> bool:
        return self.status is QuantityParseStatus.PARSED


@dataclass(frozen=True, slots=True)
class _Lexeme:
    kind: QuantityTokenKind
    raw: str
    start: int
    end: int


@dataclass(frozen=True, slots=True)
class _ScalarMeta:
    quantity: Quantity
    dimension: str
    currency: str | None
    unit: str | None
    scale_factor: Decimal | None
    scale_name: str | None
    explicit_unit: bool


@dataclass(frozen=True, slots=True)
class _Node:
    expression: Expression
    status: QuantityParseStatus = QuantityParseStatus.PARSED
    unresolved: tuple[str, ...] = ()
    meta: _ScalarMeta | None = None
    transition: Transition | None = None

    def __post_init__(self) -> None:
        if self.status is QuantityParseStatus.PARSED and self.unresolved:
            raise ValueError("PARSED nodes cannot carry unresolved reasons")
        if self.status is QuantityParseStatus.PARTIAL and not self.unresolved:
            raise ValueError("PARTIAL nodes require an explicit unresolved reason")
        if self.status in {QuantityParseStatus.AMBIGUOUS, QuantityParseStatus.UNPARSED}:
            if self.expression.kind is not ExpressionKind.UNPARSED or self.expression.children:
                raise ValueError("failed nodes must not expose partial expression trees")


def _merge_node_state(*nodes: _Node) -> tuple[QuantityParseStatus, tuple[str, ...]]:
    unresolved = tuple(dict.fromkeys(reason for node in nodes for reason in node.unresolved))
    status = QuantityParseStatus.PARTIAL if unresolved or any(node.status is QuantityParseStatus.PARTIAL for node in nodes) else QuantityParseStatus.PARSED
    return status, unresolved


class _ParseFailure(Exception):
    def __init__(self, reason: str, status: QuantityParseStatus = QuantityParseStatus.UNPARSED):
        super().__init__(reason)
        self.reason = reason
        self.status = status


_NUMERIC_CHARS = set("0123456789,.영공일이삼사오육칠팔구십백천만억조경")
_KOREAN_DIGITS = {
    "영": 0, "공": 0, "일": 1, "이": 2, "삼": 3, "사": 4,
    "오": 5, "육": 6, "칠": 7, "팔": 8, "구": 9,
}
_SMALL_SCALES = {"십": 10, "백": 100, "천": 1000}
_LARGE_SCALES = {"만": 10**4, "억": 10**8, "조": 10**12, "경": 10**16}
_ALL_SCALES = {**_SMALL_SCALES, **_LARGE_SCALES}

_TOKEN_RE = re.compile(
    r"(?P<WS>\s+)"
    r"|(?P<ARROW>->|→|⇒|⟶)"
    r"|(?P<UNCERTAINTY>\+/-|±)"
    r"|(?P<PERCENT_POINT>%p|%P|퍼센트포인트)"
    r"|(?P<PERCENT>%|퍼센트)"
    r"|(?P<RANGE>~|～|〜|–|—)"
    r"|(?P<PLUS>\+|＋)"
    r"|(?P<MINUS>−|－|-)"
    r"|(?P<MULTIPLY>×|✕|\*|[xX])"
    r"|(?P<DIVIDE>÷|/)"
    r"|(?P<LPAREN>[(（\[])"
    r"|(?P<RPAREN>[)）\]])"
    r"|(?P<CURRENCY>US\$|USD|KRW|EUR|JPY|CNY|원|달러|유로|엔|위안|[$€¥])"
    r"|(?P<UNIT>GWh|MWh|kWh|Wh|GW|MW|kW|W|kg|㎏|tonne|ton|톤|t|km|m²|㎡|m|회|번|개|명|대|시간|시|일|월|년|초)"
    r"|(?P<NUMBER>[0-9][0-9,]*(?:\.[0-9]+)?|[영공일이삼사오육칠팔구])"
    r"|(?P<SCALE>[십백천만억조경])"
    r"|(?P<WORD>[가-힣A-Za-z_]+)"
    r"|(?P<OTHER>.)"
)

_TOKEN_KIND = {
    "NUMBER": QuantityTokenKind.NUMBER,
    "SCALE": QuantityTokenKind.SCALE,
    "CURRENCY": QuantityTokenKind.CURRENCY,
    "UNIT": QuantityTokenKind.UNIT,
    "PERCENT": QuantityTokenKind.PERCENT,
    "PERCENT_POINT": QuantityTokenKind.PERCENT_POINT,
    "PLUS": QuantityTokenKind.PLUS,
    "MINUS": QuantityTokenKind.MINUS,
    "MULTIPLY": QuantityTokenKind.MULTIPLY,
    "DIVIDE": QuantityTokenKind.DIVIDE,
    "RANGE": QuantityTokenKind.RANGE,
    "UNCERTAINTY": QuantityTokenKind.UNCERTAINTY,
    "ARROW": QuantityTokenKind.ARROW,
    "LPAREN": QuantityTokenKind.LPAREN,
    "RPAREN": QuantityTokenKind.RPAREN,
    "WORD": QuantityTokenKind.WORD,
    "OTHER": QuantityTokenKind.OTHER,
}

_CURRENCY_SUFFIXES = {
    "원": ("KRW", "KRW", "currency", Decimal(1)),
    "KRW": ("KRW", "KRW", "currency", Decimal(1)),
    "달러": ("USD", "USD", "currency", Decimal(1)),
    "USD": ("USD", "USD", "currency", Decimal(1)),
    "US$": ("USD", "USD", "currency", Decimal(1)),
    "$": ("USD", "USD", "currency", Decimal(1)),
    "유로": ("EUR", "EUR", "currency", Decimal(1)),
    "EUR": ("EUR", "EUR", "currency", Decimal(1)),
    "€": ("EUR", "EUR", "currency", Decimal(1)),
    "엔": ("JPY", "JPY", "currency", Decimal(1)),
    "JPY": ("JPY", "JPY", "currency", Decimal(1)),
    "¥": ("JPY", "JPY", "currency", Decimal(1)),
    "위안": ("CNY", "CNY", "currency", Decimal(1)),
    "CNY": ("CNY", "CNY", "currency", Decimal(1)),
}

_UNIT_SUFFIXES = {
    "GW": ("W", "power", Decimal(10**9), "GW"),
    "MW": ("W", "power", Decimal(10**6), "MW"),
    "kW": ("W", "power", Decimal(10**3), "kW"),
    "W": ("W", "power", Decimal(1), "W"),
    "GWh": ("Wh", "energy", Decimal(10**9), "GWh"),
    "MWh": ("Wh", "energy", Decimal(10**6), "MWh"),
    "kWh": ("Wh", "energy", Decimal(10**3), "kWh"),
    "Wh": ("Wh", "energy", Decimal(1), "Wh"),
    "kg": ("g", "mass", Decimal(10**3), "kg"),
    "㎏": ("g", "mass", Decimal(10**3), "kg"),
    "톤": ("g", "mass", Decimal(10**6), "tonne"),
    "tonne": ("g", "mass", Decimal(10**6), "tonne"),
    "ton": ("g", "mass", Decimal(10**6), "tonne"),
    "t": ("g", "mass", Decimal(10**6), "tonne"),
    "km": ("m", "length", Decimal(10**3), "km"),
    "m": ("m", "length", Decimal(1), "m"),
    "m²": ("m2", "area", Decimal(1), "m2"),
    "㎡": ("m2", "area", Decimal(1), "m2"),
    "회": ("회", "count", Decimal(1), "회"),
    "번": ("회", "count", Decimal(1), "회"),
    "개": ("개", "count", Decimal(1), "개"),
    "명": ("명", "people", Decimal(1), "명"),
    "대": ("대", "count", Decimal(1), "대"),
    "시간": ("s", "time", Decimal(3600), "hour"),
    "시": ("s", "time", Decimal(3600), "hour"),
    "일": ("s", "time", Decimal(86400), "day"),
    "초": ("s", "time", Decimal(1), "second"),
    "월": ("month", "calendar_time", Decimal(1), "month"),
    "년": ("year", "calendar_time", Decimal(1), "year"),
}

_RECURRENCE_PREFIXES = (
    ("매분기", "quarterly"), ("분기당", "per_quarter"),
    ("매시간", "hourly"), ("시간당", "per_hour"),
    ("매일", "daily"), ("일당", "per_day"),
    ("매주", "weekly"), ("주당", "per_week"),
    ("매월", "monthly"), ("월당", "per_month"),
    ("매년", "yearly"), ("연간", "per_year"), ("연당", "per_year"),
    ("매초", "secondly"), ("초당", "per_second"),
)

_APPROX_PREFIXES = ("대략", "약")
_APPROX_SUFFIXES = ("정도", "내외", "가량")
_DIRECTION_SUFFIXES = {
    "증가": "increase", "상승": "increase", "늘어남": "increase",
    "감소": "decrease", "하락": "decrease", "줄어듦": "decrease",
    "유지": "unchanged", "변동 없음": "unchanged",
}
_COMPARATORS = (
    ("이상", ">="), ("초과", ">"), ("이하", "<="), ("미만", "<"),
)
_LABEL_PREFIXES = (
    ("공급가액", "tax_exclusive_base"),
    ("부가세", "tax_amount"),
    ("공제액", "deduction_amount"),
    ("차감액", "deduction_amount"),
    ("순액", "net_total"),
    ("총액", "gross_total"),
    ("합계", "gross_total"),
    ("세전", "gross_before_tax"),
    ("세후", "net_after_tax"),
)


def _decimal_string(value: Decimal) -> str:
    if not value.is_finite():
        raise ValueError("non-finite quantity")
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    if text in {"", "-0"}:
        return "0"
    return text


def _source_span(base: SourceSpan, start: int, end: int) -> SourceSpan:
    if start < 0 or end <= start or end > base.end - base.start:
        raise ValueError("child span is outside the supplied source slice")
    return SourceSpan(
        source_id=base.source_id,
        version_id=base.version_id,
        source_sha256=base.source_sha256,
        start=base.start + start,
        end=base.start + end,
        language=base.language,
        block_id=base.block_id,
        quote_id=base.quote_id,
        cell_id=base.cell_id,
    )


def _tokenize(text: str, base: SourceSpan) -> tuple[QuantityToken, ...]:
    result: list[QuantityToken] = []
    for match in _TOKEN_RE.finditer(text):
        kind = match.lastgroup or "OTHER"
        if kind == "WS":
            continue
        result.append(QuantityToken(
            kind=_TOKEN_KIND[kind],
            raw=match.group(),
            span=_source_span(base, match.start(), match.end()),
        ))
    return tuple(result)


def _scan_numeric_prefix(text: str, start: int, end: int) -> int:
    cursor = start
    last_numeric = start
    previous_nonspace = ""
    while cursor < end:
        char = text[cursor]
        # A compact Arabic-number + 일 is normally a day unit, not two
        # adjacent Korean numeric digits. Keep Korean forms such as 십일 intact.
        if char == "일" and cursor > start and text[cursor - 1].isdigit():
            remainder = text[cursor + 1:end]
            if not remainder or remainder.startswith("/") or remainder.isspace():
                break
        if char in _NUMERIC_CHARS:
            cursor += 1
            last_numeric = cursor
            previous_nonspace = char
            continue
        if char.isspace():
            next_cursor = cursor
            while next_cursor < end and text[next_cursor].isspace():
                next_cursor += 1
            if next_cursor < end:
                next_char = text[next_cursor]
                if next_char in _ALL_SCALES or previous_nonspace in _ALL_SCALES:
                    cursor = next_cursor
                    continue
            break
        break
    return last_numeric

def _parse_numeric_lexeme(raw: str) -> tuple[Decimal, tuple[str, ...]]:
    compact = "".join(raw.split())
    if not compact:
        raise _ParseFailure("empty_numeric_lexeme")
    tokens = re.findall(
        r"[0-9][0-9,]*(?:\.[0-9]+)?|[영공일이삼사오육칠팔구]|[십백천만억조경]",
        compact,
    )
    if "".join(tokens) != compact:
        raise _ParseFailure("unsupported_numeric_characters")
    if "," in compact:
        arabic_parts = re.findall(r"[0-9][0-9,]*(?:\.[0-9]+)?", compact)
        for part in arabic_parts:
            integer = part.split(".", 1)[0]
            if "," in integer and not re.fullmatch(r"[0-9]{1,3}(?:,[0-9]{3})+", integer):
                raise _ParseFailure("invalid_thousands_separator")
            if part.count(".") > 1:
                raise _ParseFailure("invalid_decimal")
    total = Decimal(0)
    section = Decimal(0)
    current = Decimal(0)
    has_current = False
    has_any_numeric = False
    last_small_scale = 10**9
    last_large_scale = 10**17
    scale_names: list[str] = []
    with localcontext() as context:
        context.prec = max(100, len(compact) * 2 + 20)
        for token in tokens:
            if token[0].isdigit():
                if has_current:
                    raise _ParseFailure("adjacent_numeric_terms_without_operator", QuantityParseStatus.AMBIGUOUS)
                cleaned = token.replace(",", "")
                try:
                    current = Decimal(cleaned)
                except InvalidOperation as exc:
                    raise _ParseFailure("invalid_decimal") from exc
                has_current = True
                has_any_numeric = True
                continue
            if token in _KOREAN_DIGITS:
                if has_current:
                    raise _ParseFailure("adjacent_numeric_terms_without_operator", QuantityParseStatus.AMBIGUOUS)
                current = Decimal(_KOREAN_DIGITS[token])
                has_current = True
                has_any_numeric = True
                continue
            scale = _ALL_SCALES[token]
            scale_names.append(token)
            if token in _SMALL_SCALES:
                if scale >= last_small_scale:
                    raise _ParseFailure("invalid_korean_small_scale_order", QuantityParseStatus.AMBIGUOUS)
                last_small_scale = scale
                coefficient = current if has_current else Decimal(1)
                section += coefficient * Decimal(scale)
                current = Decimal(0)
                has_current = False
            else:
                if scale >= last_large_scale:
                    raise _ParseFailure("invalid_korean_large_scale_order", QuantityParseStatus.AMBIGUOUS)
                last_large_scale = scale
                section += current if has_current else Decimal(0)
                if section == 0 and not has_current and not has_any_numeric:
                    section = Decimal(1)
                total += section * Decimal(scale)
                section = Decimal(0)
                current = Decimal(0)
                has_current = False
                last_small_scale = 10**9
        value = total + section + (current if has_current else Decimal(0))
    return value, tuple(scale_names)


def _simple_quantity(
    text: str,
    base: SourceSpan,
    start: int,
    end: int,
) -> tuple[Quantity, _ScalarMeta]:
    cursor = start
    while cursor < end and text[cursor].isspace():
        cursor += 1
    number_end = _scan_numeric_prefix(text, cursor, end)
    if number_end <= cursor:
        raise _ParseFailure("quantity_number_missing")
    raw_number = text[cursor:number_end].strip()
    suffix = text[number_end:end].strip()
    if not raw_number:
        raise _ParseFailure("quantity_number_missing")
    value, scale_names = _parse_numeric_lexeme(raw_number)
    compact_number = "".join(raw_number.split())
    numeric_terms = re.findall(r"[0-9][0-9,]*(?:\.[0-9]+)?|[영공일이삼사오육칠팔구]", compact_number)
    scale_factor: Decimal | None = Decimal(1)
    if scale_names:
        if len(numeric_terms) != 1:
            scale_factor = None
        elif len(scale_names) == 1:
            scale = scale_names[0]
            scale_factor = Decimal(_SMALL_SCALES.get(scale, _LARGE_SCALES.get(scale)))
        elif len(scale_names) == 2 and scale_names[0] in _SMALL_SCALES and scale_names[1] in _LARGE_SCALES:
            scale_factor = Decimal(_SMALL_SCALES[scale_names[0]]) * Decimal(_LARGE_SCALES[scale_names[1]])
        else:
            # Additive/consecutive scale phrases cannot be represented as one
            # inherited multiplier (e.g. 4천백만원). Keep the scalar value,
            # but refuse to infer a range multiplier from it.
            scale_factor = None
    scale_name = None
    if scale_names:
        scale_name = "compound:" + "+".join(scale_names) if len(scale_names) > 1 else scale_names[-1]

    currency = None
    unit = None
    dimension = "scalar"
    unit_factor = Decimal(1)
    explicit_unit = False
    lexical_scale = scale_name

    if suffix in {"$", "¥"}:
        raise _ParseFailure("ambiguous_currency_symbol", QuantityParseStatus.AMBIGUOUS)
    if suffix == "시":
        raise _ParseFailure("time_of_day_or_duration_ambiguous", QuantityParseStatus.AMBIGUOUS)
    if suffix in _CURRENCY_SUFFIXES:
        unit, currency, dimension, unit_factor = _CURRENCY_SUFFIXES[suffix]
        explicit_unit = True
        lexical_scale = (scale_name + suffix) if scale_name else suffix
    elif suffix in {"%", "퍼센트"}:
        unit = "ratio"
        dimension = "ratio"
        explicit_unit = True
        lexical_scale = "percent"
        unit_factor = Decimal("0.01")
    elif suffix in {"%p", "%P", "퍼센트포인트"}:
        unit = "%p"
        dimension = "percentage_point"
        explicit_unit = True
        lexical_scale = "percentage_point"
    elif suffix in _UNIT_SUFFIXES:
        unit, dimension, unit_factor, lexical_scale = _UNIT_SUFFIXES[suffix]
        explicit_unit = True
    elif suffix:
        raise _ParseFailure("unsupported_or_unconsumed_suffix", QuantityParseStatus.AMBIGUOUS)

    with localcontext() as context:
        context.prec = max(100, len(raw_number) * 2 + len(str(unit_factor)) + 20)
        canonical = value * unit_factor
    if not explicit_unit and scale_names:
        dimension = "scaled_scalar"
    quantity_span = _source_span(base, start, end)
    quantity = Quantity(
        decimal_string=_decimal_string(canonical),
        unit=unit,
        currency=currency,
        scale=lexical_scale,
        dimension=dimension,
        spans=(quantity_span,),
    )
    combined_scale = None if scale_factor is None else scale_factor * unit_factor
    meta = _ScalarMeta(
        quantity=quantity,
        dimension=dimension,
        currency=currency,
        unit=unit,
        scale_factor=combined_scale,
        scale_name=lexical_scale,
        explicit_unit=explicit_unit,
    )
    return quantity, meta

def _expr(
    kind: ExpressionKind,
    children: tuple[Expression | Quantity, ...],
    base: SourceSpan,
    start: int,
    end: int,
    *,
    operator: str | None = None,
    operator_start: int | None = None,
    operator_end: int | None = None,
    comparator: str | None = None,
    bounds: tuple[str | None, str | None] | None = None,
    inclusive: bool | None = None,
    uncertainty: str | None = None,
    frequency: str | None = None,
    basis: str | None = None,
    sign_convention: str | None = None,
    unresolved: tuple[str, ...] = (),
) -> Expression:
    operator_spans: tuple[SourceSpan, ...] = ()
    if operator_start is not None and operator_end is not None and operator_end > operator_start:
        operator_spans = (_source_span(base, operator_start, operator_end),)
    return Expression(
        kind=kind,
        children=children,
        operand_order=tuple(range(len(children))) if len(children) > 1 else (),
        comparator=comparator,
        bounds=bounds,
        inclusive=inclusive,
        uncertainty=uncertainty,
        frequency=frequency,
        basis=basis,
        spans=(_source_span(base, start, end),),
        unresolved=unresolved,
        operator=operator,
        operator_spans=operator_spans,
        sign_convention=sign_convention,
    )


def _top_level_positions(text: str, start: int, end: int, needles: tuple[str, ...]) -> list[tuple[int, str]]:
    positions: list[tuple[int, str]] = []
    depth = 0
    index = start
    while index < end:
        char = text[index]
        if char in "([（":
            depth += 1
            index += 1
            continue
        if char in ")]）":
            depth = max(0, depth - 1)
            index += 1
            continue
        if depth == 0:
            found = next((needle for needle in sorted(needles, key=len, reverse=True) if text.startswith(needle, index)), None)
            if found is not None:
                positions.append((index, found))
                index += len(found)
                continue
        index += 1
    return positions


def _trim(text: str, start: int, end: int) -> tuple[int, int]:
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    return start, end


def _compatible(left: _ScalarMeta, right: _ScalarMeta) -> bool:
    if not (
        left.dimension == right.dimension
        and left.currency == right.currency
        and left.unit == right.unit
    ):
        return False
    if left.dimension == "scaled_scalar":
        return left.scale_factor == right.scale_factor
    return True


def _replace_single_quantity(node: Expression, quantity: Quantity) -> Expression:
    if node.kind is ExpressionKind.SCALAR:
        if len(node.children) != 1 or not isinstance(node.children[0], Quantity):
            raise _ParseFailure("range_endpoint_not_scalar", QuantityParseStatus.AMBIGUOUS)
        return replace(node, children=(quantity,))
    if node.kind is not ExpressionKind.ADJUSTMENT or node.sign_convention not in {
        "unary_negative", "unary_positive", "accounting_negative", "grouping_parentheses",
    }:
        raise _ParseFailure("range_endpoint_expression_cannot_inherit_unit", QuantityParseStatus.AMBIGUOUS)
    replaced_children = []
    quantity_count = 0
    for child in node.children:
        if isinstance(child, Quantity):
            replaced_children.append(quantity)
            quantity_count += 1
        elif isinstance(child, Expression):
            updated = _replace_single_quantity(child, quantity)
            replaced_children.append(updated)
            quantity_count += 1
        else:
            raise _ParseFailure("invalid_range_endpoint_child", QuantityParseStatus.AMBIGUOUS)
    if quantity_count != 1:
        raise _ParseFailure("range_endpoint_must_contain_one_quantity", QuantityParseStatus.AMBIGUOUS)
    return replace(node, children=tuple(replaced_children))


def _inherit_range_unit(left: _Node, right: _Node) -> tuple[_Node, _Node]:
    if left.meta is None or right.meta is None:
        raise _ParseFailure("range_endpoint_not_scalar", QuantityParseStatus.AMBIGUOUS)
    lm, rm = left.meta, right.meta

    def inherited_node(source_node: _Node, template: _ScalarMeta, *, apply_scale: bool) -> _Node:
        source = source_node.meta.quantity
        if apply_scale and template.scale_factor is None:
            raise _ParseFailure("ambiguous_compound_range_scale", QuantityParseStatus.AMBIGUOUS)
        factor = template.scale_factor if apply_scale else Decimal(1)
        with localcontext() as context:
            context.prec = max(100, len(source.decimal_string) + len(str(factor)) + 20)
            value = Decimal(source.decimal_string) * factor
        quantity = Quantity(
            decimal_string=_decimal_string(value),
            unit=template.unit,
            currency=template.currency,
            scale=template.scale_name,
            dimension=template.dimension,
            spans=source.spans,
        )
        expression = _replace_single_quantity(source_node.expression, quantity)
        expression = replace(expression, basis=expression.basis or "unit_inherited_from_range_endpoint")
        meta = _ScalarMeta(
            quantity, template.dimension, template.currency, template.unit,
            template.scale_factor, template.scale_name, template.explicit_unit,
        )
        return _Node(expression, source_node.status, source_node.unresolved, meta, source_node.transition)

    if _compatible(lm, rm):
        return left, right

    left_plain = lm.dimension == "scalar" and not lm.explicit_unit and lm.scale_factor == Decimal(1)
    right_plain = rm.dimension == "scalar" and not rm.explicit_unit and rm.scale_factor == Decimal(1)
    left_scaled = lm.dimension == "scaled_scalar" and not lm.explicit_unit
    right_scaled = rm.dimension == "scaled_scalar" and not rm.explicit_unit

    # A plain number inherits the complete scale and unit from the other endpoint.
    if left_plain and (rm.explicit_unit or right_scaled):
        return inherited_node(left, rm, apply_scale=True), right
    if right_plain and (lm.explicit_unit or left_scaled):
        return left, inherited_node(right, lm, apply_scale=True)

    # A unitless scaled amount can inherit a currency marker only when both
    # endpoints already express the same magnitude scale.
    if left_scaled and rm.dimension == "currency" and lm.scale_factor == rm.scale_factor:
        return inherited_node(left, rm, apply_scale=False), right
    if right_scaled and lm.dimension == "currency" and rm.scale_factor == lm.scale_factor:
        return left, inherited_node(right, lm, apply_scale=False)

    # A scalar endpoint may inherit a small/large numeric scale from a scaled scalar.
    if left_plain and right_scaled:
        return inherited_node(left, rm, apply_scale=True), right
    if right_plain and left_scaled:
        return left, inherited_node(right, lm, apply_scale=True)

    raise _ParseFailure("incompatible_range_endpoints", QuantityParseStatus.AMBIGUOUS)

class _QuantityParser:
    def __init__(self, text: str, base: SourceSpan, accounting_context: bool):
        self.text = text
        self.base = base
        self.accounting_context = accounting_context

    def parse(self) -> _Node:
        start, end = _trim(self.text, 0, len(self.text))
        if start >= end:
            raise _ParseFailure("empty_quantity")
        return self._parse_segment(start, end)

    def _parse_segment(self, start: int, end: int) -> _Node:
        start, end = _trim(self.text, start, end)
        raw = self.text[start:end]
        if not raw:
            raise _ParseFailure("empty_quantity")
        if raw.startswith(("$", "¥")):
            raise _ParseFailure("ambiguous_currency_symbol", QuantityParseStatus.AMBIGUOUS)
        if (
            re.fullmatch(r"\d{4}-\d{1,2}-\d{1,2}", raw)
            or re.fullmatch(r"(?:18|19|20|21)\d{2}\s*년", raw)
            or re.fullmatch(r"(?:1[0-2]|0?[1-9])\s*월", raw)
            or re.fullmatch(r"(?:18|19|20|21)\d{2}\s*년\s*(?:~|～|〜|–|—|에서|부터)\s*(?:18|19|20|21)\d{2}\s*년?(?:까지)?", raw)
        ):
            raise _ParseFailure("date_or_period_like_not_quantity", QuantityParseStatus.AMBIGUOUS)

        # A full arrow expression is a transition, never a subtraction or range.
        direction = "unknown"
        direction_match = re.search(r"\s*(증가|상승|감소|하락|유지|변동 없음)$", raw)
        arrow_end = end
        if direction_match:
            direction = _DIRECTION_SUFFIXES[direction_match.group(1)]
            arrow_end = start + direction_match.start()
        arrows = _top_level_positions(self.text, start, arrow_end, ("→", "⇒", "⟶", "->"))
        if arrows:
            if len(arrows) != 1:
                raise _ParseFailure("multiple_transition_arrows", QuantityParseStatus.AMBIGUOUS)
            op_start, op = arrows[0]
            left = self._parse_child(start, op_start, allow_grouping_scalar=True)
            right = self._parse_child(op_start + len(op), arrow_end, allow_grouping_scalar=True)
            if left.status is not QuantityParseStatus.PARSED or right.status is not QuantityParseStatus.PARSED:
                raise _ParseFailure("unresolved_transition_endpoint", QuantityParseStatus.AMBIGUOUS)
            left, right = _inherit_range_unit(left, right)
            transition = Transition(
                before=left.expression,
                after=right.expression,
                delta=None,
                direction=direction,
                spans=(_source_span(self.base, start, end),),
            )
            expression = _expr(
                ExpressionKind.ADJUSTMENT, (left.expression, right.expression),
                self.base, start, end, operator=op, operator_start=op_start,
                operator_end=op_start + len(op), comparator=direction, basis="transition",
            )
            return _Node(expression, transition=transition)

        # Parenthetical uncertainty and tax/accounting qualifiers attach to the whole amount.
        trailing = self._trailing_parenthetical(start, end)
        if trailing is not None:
            open_at, close_at = trailing
            inner_start, inner_end = _trim(self.text, open_at + 1, close_at)
            inner = self.text[inner_start:inner_end]
            if inner.startswith("±") or inner.startswith("+/-"):
                op = "±" if inner.startswith("±") else "+/-"
                tolerance_start = inner_start + len(op)
                base_node = self._parse_segment(start, open_at)
                tolerance = self._parse_segment(tolerance_start, inner_end)
                if base_node.status is not QuantityParseStatus.PARSED or tolerance.status is not QuantityParseStatus.PARSED or base_node.meta is None or tolerance.meta is None:
                    raise _ParseFailure("unresolved_uncertainty", QuantityParseStatus.AMBIGUOUS)
                if tolerance.meta.dimension == "ratio":
                    uncertainty_kind = "relative"
                elif tolerance.meta.dimension == "percentage_point" and base_node.meta.dimension == "ratio":
                    uncertainty_kind = "percentage_point"
                elif _compatible(base_node.meta, tolerance.meta):
                    uncertainty_kind = "absolute"
                else:
                    raise _ParseFailure("incompatible_uncertainty_dimensions", QuantityParseStatus.AMBIGUOUS)
                expression = _expr(
                    ExpressionKind.UNCERTAINTY,
                    (base_node.expression, tolerance.expression),
                    self.base, start, end, operator=op,
                    operator_start=inner_start, operator_end=inner_start + len(op),
                    uncertainty=uncertainty_kind,
                )
                return _Node(expression)
            tax_node = self._parse_tax_or_basis_annotation(start, end, open_at, close_at)
            if tax_node is not None:
                return tax_node
            # Not a recognized annotation: continue so grouped arithmetic operands
            # can be parsed by the expression grammar below.

        # Explicit recurrence prefixes are parsed before ordinary words.
        for prefix, frequency in _RECURRENCE_PREFIXES:
            if raw.startswith(prefix) and len(raw) > len(prefix):
                child_start = start + len(prefix)
                child = self._parse_segment(child_start, end)
                expression = _expr(
                    ExpressionKind.RECURRENCE, (child.expression,), self.base,
                    start, end, operator=prefix, operator_start=start,
                    operator_end=start + len(prefix), frequency=frequency, basis="prefix", unresolved=child.unresolved,
                )
                return _Node(expression, child.status, child.unresolved)

        annual_count = re.match(r"^(?:연|매년)\s*(.+)$", raw)
        if annual_count:
            child_start = start + annual_count.start(1)
            child = self._parse_segment(child_start, end)
            operator_text = raw[:annual_count.start(1)].strip()
            expression = _expr(
                ExpressionKind.RECURRENCE, (child.expression,), self.base,
                start, end, operator=operator_text,
                operator_start=start, operator_end=start + len(operator_text),
                frequency="per_year", basis="annual_count", unresolved=child.unresolved,
            )
            return _Node(expression, child.status, child.unresolved)

        # Recurrence suffixes are not generic division operators.
        recurrence_suffixes = ("/분기", "/시간", "/월", "/년", "/일", "/주", "/초")
        for suffix in recurrence_suffixes:
            if raw.endswith(suffix) and len(raw) > len(suffix):
                child_end = end - len(suffix)
                child = self._parse_segment(start, child_end)
                frequency = {
                    "/분기": "per_quarter", "/시간": "per_hour", "/월": "per_month",
                    "/년": "per_year", "/일": "per_day", "/주": "per_week", "/초": "per_second",
                }[suffix]
                expression = _expr(
                    ExpressionKind.RECURRENCE, (child.expression,), self.base,
                    start, end, operator=suffix, operator_start=child_end,
                    operator_end=end, frequency=frequency, basis="suffix", unresolved=child.unresolved,
                )
                return _Node(expression, child.status, child.unresolved)

        # Repeated amount: 3억원씩 2회.
        repeated = re.match(r"^(?P<amount>.*?)\s*(?P<op>씩)\s*(?P<count>.+?)\s*(?P<unit>회|번)$", raw)
        if repeated:
            left_end = start + repeated.end("amount")
            right_start = start + repeated.start("count")
            left = self._parse_child(start, left_end, allow_grouping_scalar=True)
            right = self._parse_child(right_start, end, allow_grouping_scalar=True)
            if left.status is not QuantityParseStatus.PARSED or right.status is not QuantityParseStatus.PARSED:
                raise _ParseFailure("unresolved_repeated_quantity", QuantityParseStatus.AMBIGUOUS)
            op_start = start + repeated.start("op")
            expression = _expr(
                ExpressionKind.MULTIPLY, (left.expression, right.expression),
                self.base, start, end, operator="씩",
                operator_start=op_start, operator_end=op_start + 1,
                basis="repeated_count",
            )
            return _Node(expression)

        # Approximation and lower/upper bound qualifiers.
        for prefix in _APPROX_PREFIXES:
            if raw.startswith(prefix) and len(raw) > len(prefix) and (raw[len(prefix)].isspace() or raw[len(prefix)].isdigit() or raw[len(prefix)] in "(（"):
                child_start = start + len(prefix)
                child = self._parse_segment(child_start, end)
                expression = _expr(
                    ExpressionKind.APPROXIMATION, (child.expression,), self.base,
                    start, end, operator=prefix, operator_start=start,
                    operator_end=start + len(prefix), basis="approximate", unresolved=child.unresolved,
                )
                return _Node(expression, child.status, child.unresolved, child.meta)
        for prefix, comparator in (("최소", ">="), ("최대", "<=")):
            if raw.startswith(prefix) and len(raw) > len(prefix):
                child_start = start + len(prefix)
                child = self._parse_segment(child_start, end)
                expression = _expr(
                    ExpressionKind.COMPARISON, (child.expression,), self.base,
                    start, end, operator=prefix, operator_start=start,
                    operator_end=start + len(prefix), comparator=comparator,
                    inclusive=True, unresolved=child.unresolved, basis="bound",
                )
                return _Node(expression, child.status, child.unresolved, child.meta)

        # Prefix labels preserve gross/net/tax/deduction context without inventing amounts.
        for prefix, basis in _LABEL_PREFIXES:
            if raw.startswith(prefix) and len(raw) > len(prefix) and raw[len(prefix)].isspace():
                child_start = start + len(prefix)
                child = self._parse_segment(child_start, end)
                expression = _expr(
                    ExpressionKind.ADJUSTMENT, (child.expression,), self.base,
                    start, end, operator=prefix, operator_start=start,
                    operator_end=start + len(prefix), basis=basis, unresolved=child.unresolved,
                )
                return _Node(expression, child.status, child.unresolved)

        # Suffix approximation and comparison markers.
        for suffix in _APPROX_SUFFIXES:
            if raw.endswith(suffix) and len(raw) > len(suffix):
                child_end = end - len(suffix)
                child = self._parse_segment(start, child_end)
                expression = _expr(
                    ExpressionKind.APPROXIMATION, (child.expression,), self.base,
                    start, end, operator=suffix, operator_start=child_end,
                    operator_end=end, basis="approximate",
                )
                return _Node(expression, child.status, child.unresolved, child.meta)
        for suffix, comparator in _COMPARATORS:
            if raw.endswith(suffix) and len(raw) > len(suffix):
                child_end = end - len(suffix)
                child = self._parse_segment(start, child_end)
                expression = _expr(
                    ExpressionKind.COMPARISON, (child.expression,), self.base,
                    start, end, operator=suffix, operator_start=child_end,
                    operator_end=end, comparator=comparator,
                    inclusive=comparator in {">=", "<="}, basis="bound", unresolved=child.unresolved,
                )
                return _Node(expression, child.status, child.unresolved, child.meta)

        # Parentheses are resolved by the shared child parser so grouping and accounting signs follow one rule.
        if raw[0] in "(（[" and raw[-1] in ")）]" and self._outer_parentheses(start, end):
            return self._parse_child(start, end)

        # Relative/absolute uncertainty: 3억원 ± 10% or 3억원 ± 10만원.
        uncertainty_positions = _top_level_positions(self.text, start, end, ("±", "+/-"))
        if uncertainty_positions:
            if len(uncertainty_positions) != 1:
                raise _ParseFailure("multiple_uncertainty_operators", QuantityParseStatus.AMBIGUOUS)
            op_start, op = uncertainty_positions[0]
            left = self._parse_child(start, op_start, allow_grouping_scalar=True)
            right = self._parse_child(op_start + len(op), end, allow_grouping_scalar=True)
            if left.status is not QuantityParseStatus.PARSED or right.status is not QuantityParseStatus.PARSED or left.meta is None or right.meta is None:
                raise _ParseFailure("unresolved_uncertainty", QuantityParseStatus.AMBIGUOUS)
            if right.meta.dimension == "ratio":
                uncertainty_kind = "relative"
            elif right.meta.dimension == "percentage_point" and left.meta.dimension == "ratio":
                uncertainty_kind = "percentage_point"
            elif _compatible(left.meta, right.meta):
                uncertainty_kind = "absolute"
            else:
                raise _ParseFailure("incompatible_uncertainty_dimensions", QuantityParseStatus.AMBIGUOUS)
            expression = _expr(
                ExpressionKind.UNCERTAINTY, (left.expression, right.expression),
                self.base, start, end, operator=op,
                operator_start=op_start, operator_end=op_start + len(op),
                uncertainty=uncertainty_kind,
            )
            return _Node(expression)

        # Explicit range operators and Korean range constructions.
        range_positions = _top_level_positions(self.text, start, end, ("~", "～", "〜", "–", "—"))
        if not range_positions:
            korean_range = re.match(r"^(.*?)\s*(?:에서|부터)\s*(.*?)\s*(?:사이|까지)$", raw)
            if korean_range:
                left_start = start + korean_range.start(1)
                left_end = start + korean_range.end(1)
                right_start = start + korean_range.start(2)
                right_end = start + korean_range.end(2)
                left = self._parse_child(left_start, left_end, allow_grouping_scalar=True)
                right = self._parse_child(right_start, right_end, allow_grouping_scalar=True)
                left, right = _inherit_range_unit(left, right)
                operator_text = "에서" if "에서" in raw else "부터"
                op_start = start + raw.find(operator_text)
                status, unresolved = _merge_node_state(left, right)
                expression = _expr(
                    ExpressionKind.RANGE, (left.expression, right.expression),
                    self.base, start, end, operator=operator_text,
                    operator_start=op_start, operator_end=op_start + len(operator_text),
                    inclusive=True, unresolved=unresolved,
                )
                return _Node(expression, status, unresolved)
        if range_positions:
            if len(range_positions) != 1:
                raise _ParseFailure("multiple_range_operators", QuantityParseStatus.AMBIGUOUS)
            op_start, op = range_positions[0]
            left = self._parse_child(start, op_start, allow_grouping_scalar=True)
            right = self._parse_child(op_start + len(op), end, allow_grouping_scalar=True)
            left, right = _inherit_range_unit(left, right)
            status, unresolved = _merge_node_state(left, right)
            expression = _expr(
                ExpressionKind.RANGE, (left.expression, right.expression),
                self.base, start, end, operator=op,
                operator_start=op_start, operator_end=op_start + len(op),
                inclusive=True, unresolved=unresolved,
            )
            return _Node(expression, status, unresolved)

        # A from-to expression ending in increase/decrease is a transition.
        korean_transition = re.match(r"^(.*?)\s*에서\s*(.*?)\s*으로\s*(증가|상승|감소|하락|유지)$", raw)
        if korean_transition:
            left = self._parse_child(start + korean_transition.start(1), start + korean_transition.end(1), allow_grouping_scalar=True)
            right = self._parse_child(start + korean_transition.start(2), start + korean_transition.end(2), allow_grouping_scalar=True)
            direction = _DIRECTION_SUFFIXES[korean_transition.group(3)]
            left, right = _inherit_range_unit(left, right)
            op_start = start + raw.find("에서")
            transition = Transition(
                before=left.expression, after=right.expression, delta=None,
                direction=direction, spans=(_source_span(self.base, start, end),),
            )
            expression = _expr(
                ExpressionKind.ADJUSTMENT, (left.expression, right.expression),
                self.base, start, end, operator="에서",
                operator_start=op_start, operator_end=op_start + 2,
                basis="transition",
            )
            return _Node(expression, transition=transition)

        # Part-of relation: total amount 중 component amount.
        part_positions = _top_level_positions(self.text, start, end, (" 중 ",))
        if part_positions:
            if len(part_positions) != 1:
                raise _ParseFailure("multiple_partitive_markers", QuantityParseStatus.AMBIGUOUS)
            op_start, op = part_positions[0]
            left = self._parse_child(start, op_start, allow_grouping_scalar=True)
            right = self._parse_child(op_start + len(op), end, allow_grouping_scalar=True)
            if left.meta is None or right.meta is None or not _compatible(left.meta, right.meta):
                raise _ParseFailure("incompatible_partitive_quantities", QuantityParseStatus.AMBIGUOUS)
            status, unresolved = _merge_node_state(left, right)
            expression = _expr(
                ExpressionKind.PARTITIVE, (left.expression, right.expression),
                self.base, start, end, operator="중",
                operator_start=op_start + 1, operator_end=op_start + 2,
                basis="part_of", unresolved=unresolved,
            )
            return _Node(expression, status, unresolved)

        # Deduction phrasing is subtraction, not a second independent amount.
        deduction = re.match(r"^(.*?)\s*에서\s*(.*?)\s*(?:을|를)?\s*(?:공제|차감)$", raw)
        if deduction:
            left = self._parse_child(start + deduction.start(1), start + deduction.end(1), allow_grouping_scalar=True)
            right = self._parse_child(start + deduction.start(2), start + deduction.end(2), allow_grouping_scalar=True)
            if left.meta is None or right.meta is None or not _compatible(left.meta, right.meta):
                raise _ParseFailure("incompatible_deduction_quantities", QuantityParseStatus.AMBIGUOUS)
            deduction_word = "공제" if "공제" in raw else "차감"
            op_start = start + raw.rfind(deduction_word)
            status, unresolved = _merge_node_state(left, right)
            expression = _expr(
                ExpressionKind.SUBTRACT, (left.expression, right.expression),
                self.base, start, end, operator=deduction_word,
                operator_start=op_start, operator_end=op_start + len(deduction_word),
                basis="deduction", unresolved=unresolved,
            )
            return _Node(expression, status, unresolved)

        # Arithmetic precedence: addition/subtraction, then multiplication/division.
        add_positions = []
        for pos, op in _top_level_positions(self.text, start, end, ("+", "＋", "-", "−", "－")):
            if pos <= start:
                continue
            previous = pos - 1
            while previous >= start and self.text[previous].isspace():
                previous -= 1
            if previous < start or self.text[previous] in "+＋-−－×✕*/÷":
                continue
            add_positions.append((pos, op))
        if add_positions:
            op_start, op = add_positions[-1]
            if op == "-" and (
                op_start == start or op_start + len(op) >= end
                or not self.text[op_start - 1].isspace()
                or not self.text[op_start + len(op)].isspace()
            ):
                raise _ParseFailure("ambiguous_ascii_hyphen_range_or_subtraction", QuantityParseStatus.AMBIGUOUS)
            left = self._parse_child(start, op_start, allow_grouping_scalar=True)
            right = self._parse_child(op_start + len(op), end, allow_grouping_scalar=True)
            if left.meta is None or right.meta is None:
                raise _ParseFailure("unresolved_arithmetic_operand", QuantityParseStatus.AMBIGUOUS)
            if not _compatible(left.meta, right.meta):
                reason = "incompatible_addition_dimensions" if op in {"+", "＋"} else "incompatible_subtraction_dimensions"
                raise _ParseFailure(reason, QuantityParseStatus.AMBIGUOUS)
            kind = ExpressionKind.ADD if op in {"+", "＋"} else ExpressionKind.SUBTRACT
            expression = _expr(
                kind, (left.expression, right.expression), self.base,
                start, end, operator=op, operator_start=op_start,
                operator_end=op_start + len(op),
            )
            return _Node(expression, meta=left.meta)

        multiply_positions = _top_level_positions(self.text, start, end, ("×", "✕", "*", "÷", "/"))
        if multiply_positions:
            if len(multiply_positions) != 1:
                op_start, op = multiply_positions[-1]
            else:
                op_start, op = multiply_positions[0]
            left = self._parse_child(start, op_start, allow_grouping_scalar=True)
            right = self._parse_child(op_start + len(op), end, allow_grouping_scalar=True)
            kind = ExpressionKind.DIVIDE if op in {"÷", "/"} else ExpressionKind.MULTIPLY
            status, unresolved = _merge_node_state(left, right)
            expression = _expr(
                kind, (left.expression, right.expression), self.base,
                start, end, operator=op, operator_start=op_start,
                operator_end=op_start + len(op), unresolved=unresolved,
            )
            return _Node(expression, status, unresolved)

        # Percent-of preserves an explicit numeric base when one is present.
        percent_of = re.match(r"^(.+?)(?:의)\s*(.+)$", raw)
        if percent_of and re.search(r"(?:%|퍼센트)", percent_of.group(2)):
            base_label = percent_of.group(1).strip()
            base_start = start + percent_of.start(1)
            base_end = start + percent_of.end(1)
            percent_start = start + percent_of.start(2)
            percent = self._parse_child(percent_start, end, allow_grouping_scalar=True)
            if (
                percent.status is not QuantityParseStatus.PARSED
                or percent.meta is None
                or percent.meta.dimension != "ratio"
            ):
                raise _ParseFailure(
                    "percent_of_requires_ratio_operand",
                    QuantityParseStatus.AMBIGUOUS,
                )
            try:
                base_node = self._parse_child(base_start, base_end, allow_grouping_scalar=True)
            except _ParseFailure:
                base_node = None
            if base_node is not None and base_node.status is QuantityParseStatus.PARSED and base_node.meta is not None:
                status, unresolved = _merge_node_state(base_node, percent)
                expression = _expr(
                    ExpressionKind.PERCENT_OF, (base_node.expression, percent.expression), self.base,
                    start, end, operator="의",
                    operator_start=start + percent_of.start(1) + len(percent_of.group(1)),
                    operator_end=start + percent_of.start(1) + len(percent_of.group(1)) + 1, basis="explicit_base_quantity",
                    unresolved=unresolved,
                )
                return _Node(expression, status, unresolved)
            unresolved = tuple(dict.fromkeys(("base_quantity_not_stated",) + (() if base_node is None else base_node.unresolved) + percent.unresolved))
            expression = _expr(
                ExpressionKind.PERCENT_OF, (percent.expression,), self.base,
                start, end, operator="의",
                operator_start=start + percent_of.start(1) + len(percent_of.group(1)),
                operator_end=start + percent_of.start(1) + len(percent_of.group(1)) + 1, basis=base_label, unresolved=unresolved,
            )
            return _Node(expression, QuantityParseStatus.PARTIAL, unresolved)

        # Unary signs are handled only after binary operators have split the expression.
        if raw[0] in "+＋-−－" and len(raw) > 1:
            child = self._parse_child(start + 1, end, allow_grouping_scalar=True)
            negative = raw[0] in "-−－"
            meta = child.meta
            if negative and meta is not None:
                if Decimal(meta.quantity.decimal_string) < 0:
                    raise _ParseFailure("double_unary_negative", QuantityParseStatus.AMBIGUOUS)
                quantity = meta.quantity
                signed = Quantity(
                    decimal_string=_decimal_string(Decimal(quantity.decimal_string).copy_negate()),
                    unit=quantity.unit, currency=quantity.currency,
                    scale=quantity.scale, dimension=quantity.dimension,
                    spans=quantity.spans,
                )
                meta = _ScalarMeta(
                    signed, meta.dimension, meta.currency, meta.unit,
                    meta.scale_factor, meta.scale_name, meta.explicit_unit,
                )
            expression = _expr(
                ExpressionKind.ADJUSTMENT, (child.expression,), self.base,
                start, end, operator=raw[0], operator_start=start,
                operator_end=start + 1, basis="unary_sign",
                sign_convention="unary_negative" if negative else "unary_positive",
                unresolved=child.unresolved,
            )
            return _Node(expression, child.status, child.unresolved, meta, child.transition)

        quantity, meta = _simple_quantity(self.text, self.base, start, end)
        expression = _expr(ExpressionKind.SCALAR, (quantity,), self.base, start, end)
        return _Node(expression, meta=meta)

    def _parse_child(self, start: int, end: int, *, allow_grouping_scalar: bool = False) -> _Node:
        start, end = _trim(self.text, start, end)
        if end - start >= 2 and self.text[start] in "(（[" and self.text[end - 1] in ")）]" and self._outer_parentheses(start, end):
            inner = self._parse_segment(start + 1, end - 1)
            if inner.meta is not None and inner.expression.kind is ExpressionKind.SCALAR:
                if not allow_grouping_scalar and not self.accounting_context:
                    raise _ParseFailure("parenthesized_sign_ambiguous", QuantityParseStatus.AMBIGUOUS)
                if allow_grouping_scalar:
                    expression = _expr(
                        ExpressionKind.ADJUSTMENT, (inner.expression,), self.base,
                        start, end, operator="()", operator_start=start,
                        operator_end=start + 1, basis="grouping",
                        sign_convention="grouping_parentheses",
                        unresolved=inner.unresolved,
                    )
                    return _Node(expression, inner.status, inner.unresolved, inner.meta, inner.transition)
                quantity = inner.meta.quantity
                if Decimal(quantity.decimal_string) < 0:
                    raise _ParseFailure("double_accounting_sign", QuantityParseStatus.AMBIGUOUS)
                negative = Quantity(
                    decimal_string=_decimal_string(Decimal(quantity.decimal_string).copy_negate()),
                    unit=quantity.unit, currency=quantity.currency,
                    scale=quantity.scale, dimension=quantity.dimension,
                    spans=quantity.spans,
                )
                meta = _ScalarMeta(
                    negative, inner.meta.dimension, inner.meta.currency, inner.meta.unit,
                    inner.meta.scale_factor, inner.meta.scale_name, inner.meta.explicit_unit,
                )
                expression = _expr(
                    ExpressionKind.ADJUSTMENT, (negative,), self.base, start, end,
                    operator="()", operator_start=start, operator_end=start + 1,
                    basis="accounting_parentheses", sign_convention="accounting_negative",
                    unresolved=inner.unresolved,
                )
                return _Node(expression, inner.status, inner.unresolved, meta, inner.transition)
            expression = _expr(
                ExpressionKind.ADJUSTMENT, (inner.expression,), self.base,
                start, end, operator="()", operator_start=start,
                operator_end=start + 1, basis="grouping",
                sign_convention="grouping_parentheses",
                unresolved=inner.unresolved,
            )
            return _Node(expression, inner.status, inner.unresolved, inner.meta, inner.transition)
        return self._parse_segment(start, end)

    def _outer_parentheses(self, start: int, end: int) -> bool:
        opening = self.text[start]
        closing = { "(": ")", "（": "）", "[": "]" }[opening]
        depth = 0
        for index in range(start, end):
            char = self.text[index]
            if char == opening:
                depth += 1
            elif char == closing:
                depth -= 1
                if depth == 0:
                    return index == end - 1
                if depth < 0:
                    return False
        return False

    def _trailing_parenthetical(self, start: int, end: int) -> tuple[int, int] | None:
        if end <= start or self.text[end - 1] not in ")）":
            return None
        depth = 0
        opening = None
        for index in range(end - 1, start - 1, -1):
            char = self.text[index]
            if char in ")）":
                depth += 1
            elif char in "(（":
                depth -= 1
                if depth == 0:
                    opening = index
                    break
        if opening is None or opening == start:
            return None
        return opening, end - 1

    def _parse_tax_or_basis_annotation(self, start: int, end: int, open_at: int, close_at: int) -> _Node | None:
        inner_start, inner_end = _trim(self.text, open_at + 1, close_at)
        annotation = self.text[inner_start:inner_end]

        # Gross/net qualifiers are accepted only as a complete annotation.
        gross_basis = {
            "세전": "gross_before_tax", "총액": "gross_total",
            "합계": "gross_total", "세후": "net_after_tax", "순액": "net_total",
        }
        if annotation in gross_basis:
            base_node = self._parse_segment(start, open_at)
            status, unresolved = _merge_node_state(base_node)
            expression = _expr(
                ExpressionKind.ADJUSTMENT, (base_node.expression,), self.base,
                start, end, operator=annotation, operator_start=inner_start,
                operator_end=inner_end, basis=gross_basis[annotation],
                unresolved=unresolved,
            )
            return _Node(expression, status, unresolved, base_node.meta)

        label_match = re.search(r"(부가세|세금)", annotation)
        if label_match is None:
            return None
        tax_label = label_match.group(1)
        before_label = annotation[:label_match.start()].strip()
        after_label = annotation[label_match.end():].strip()
        component_text = None
        component_start = None
        qualifier = None

        if before_label:
            if after_label not in {"포함", "별도"}:
                return None
            component_text = before_label
            component_start = inner_start + annotation.index(before_label)
            qualifier = after_label
        else:
            match = re.fullmatch(r"(?:(?P<component>.+?)\s+)?(?P<qualifier>포함|별도)", after_label)
            if match is None:
                return None
            component_text = match.group("component")
            qualifier = match.group("qualifier")
            if component_text is not None:
                after_raw = annotation[label_match.end():]
                leading_space = len(after_raw) - len(after_raw.lstrip())
                component_start = inner_start + label_match.end() + leading_space + after_label.index(component_text)

        base_node = self._parse_segment(start, open_at)
        if base_node.meta is not None and base_node.meta.dimension != "currency":
            raise _ParseFailure("tax_base_not_currency", QuantityParseStatus.AMBIGUOUS)
        if base_node.meta is None and base_node.status is QuantityParseStatus.PARSED:
            raise _ParseFailure("tax_base_not_currency", QuantityParseStatus.AMBIGUOUS)
        component_node = None
        if component_text is not None:
            if not component_text.strip():
                return None
            component_node = self._parse_segment(component_start, component_start + len(component_text))
            if component_node.status is not QuantityParseStatus.PARSED or component_node.meta is None:
                raise _ParseFailure("unresolved_tax_component", QuantityParseStatus.AMBIGUOUS)

        tax_unresolved: tuple[str, ...] = ()
        if component_node is not None:
            component_meta = component_node.meta
            if component_meta.dimension == "ratio":
                if qualifier == "별도":
                    tax_unresolved = ("tax_amount_not_stated",)
            elif component_meta.dimension == "currency":
                if base_node.meta is None or base_node.meta.dimension != "currency":
                    raise _ParseFailure("tax_base_not_currency", QuantityParseStatus.AMBIGUOUS)
                if component_meta.currency != base_node.meta.currency:
                    raise _ParseFailure("tax_component_currency_mismatch", QuantityParseStatus.AMBIGUOUS)
            else:
                raise _ParseFailure("tax_component_dimension_mismatch", QuantityParseStatus.AMBIGUOUS)
        elif qualifier == "별도":
            tax_unresolved = ("tax_amount_not_stated",)

        base_status, base_unresolved = _merge_node_state(base_node)
        unresolved = tuple(dict.fromkeys(base_unresolved + tax_unresolved))
        status = QuantityParseStatus.PARTIAL if unresolved else base_status
        children = (base_node.expression,) if component_node is None else (base_node.expression, component_node.expression)
        operator_start = inner_start + label_match.start(1)
        operator_end = operator_start + len(tax_label)
        basis = "tax_included" if qualifier == "포함" else "tax_excluded"
        expression = _expr(
            ExpressionKind.ADJUSTMENT, children, self.base, start, end,
            operator=tax_label, operator_start=operator_start,
            operator_end=operator_end, basis=basis, unresolved=unresolved,
        )
        return _Node(expression, status, unresolved)

def parse_quantity_expression(
    source_text: str,
    *,
    source_span: SourceSpan,
    accounting_context: bool = False,
) -> QuantityParseResult:
    """Parse one quantity-bearing source slice without altering its source.

    source_text must be the exact decoded text covered by source_span. Offsets
    in every token, operator, quantity, and expression remain absolute offsets
    into the original decoded document. A successful parse is syntax only; it
    does not create evidence authority or a standalone Fact.
    """
    if not isinstance(source_text, str):
        raise TypeError("source_text must be str")
    if not isinstance(source_span, SourceSpan):
        raise TypeError("source_span must be SourceSpan")
    if source_span.end - source_span.start != len(source_text):
        raise ValueError("source_span length must match source_text")
    tokens = _tokenize(source_text, source_span)
    try:
        parser = _QuantityParser(source_text, source_span, accounting_context)
        node = parser.parse()
        return QuantityParseResult(
            status=node.status,
            expression=node.expression,
            span=source_span,
            tokens=tokens,
            unresolved=node.unresolved,
            transition=node.transition,
        )
    except _ParseFailure as failure:
        expression = Expression(
            kind=ExpressionKind.UNPARSED,
            spans=(source_span,),
            unresolved=(failure.reason,),
        )
        return QuantityParseResult(
            status=failure.status,
            expression=expression,
            span=source_span,
            tokens=tokens,
            unresolved=(failure.reason,),
        )
