"""Bounded Korean proposition analysis for the 0.6 evidence checks.

A typed observation can require review but never establishes source authority.
Keep a lexical qualifier as well as its family: 'maximum' and 'not above'
need not express the same assertion. Offsets refer to the comparison text.
"""
import re
import unicodedata
from typing import NamedTuple


class Qualifier(NamedTuple):
    family: str
    wording: str


def range_symbol(char):
    """Classify only at numeric boundaries, without rewriting signs globally."""
    if len(char) != 1:
        return None
    if char in "~∼～〜﹏∽":
        return "tilde"
    if char in "…⋯‥":
        return "ellipsis"
    if unicodedata.category(char) == "Pd" or char == "−":
        return "dash"
    return None


_ARITHMETIC = {
    **dict.fromkeys("×*∗＊✕✖⋅·∙⨉⨯xXｘＸ", "multiply"),
    **dict.fromkeys("÷/／∕⁄", "divide"),
    **dict.fromkeys("+＋", "add"),
}


def symbolic_roles(text, quantities):
    """Keep ranges and ordered operands attached without evaluating math."""
    roles = [[] for _ in quantities]
    linked = set()
    for i, (left, right) in enumerate(zip(quantities, quantities[1:])):
        separator = text[left.end:right.start].strip()
        # The numeric lexer may own the right-hand sign or approximation.
        if not separator and (right.sign or right.bound):
            separator = right.raw.lstrip()[:1]
        if not separator and left.unit == "x":
            separator = "x"
        # Group delimiters may close the first operand, open the next,
        # or surround an operator and its argument. Keep the operand order.
        grouped = separator.strip("()（）[]{} \t\r\n")
        operator = _ARITHMETIC.get(grouped)
        # Storage specifications conventionally pair a power rating and
        # an energy rating with a slash, e.g. 10 MW / 40 MWh.
        if separator in ("/", "／") and (
            (left.unit in ("mw", "gw") and right.unit in ("kwh", "mwh", "gwh"))
            or (right.unit in ("mw", "gw") and left.unit in ("kwh", "mwh", "gwh"))
        ):
            linked.update(((i, "right"), (i + 1, "left")))
            continue
        if operator:
            expression = (left.signal, operator, right.signal)
            roles[i].append(("lhs", expression))
            roles[i + 1].append(("rhs", expression))
            linked.update(((i, "right"), (i + 1, "left")))
            continue
        family = range_symbol(separator)
        if family:
            pair = (left.signal, family, right.signal)
            roles[i].append(("start", pair))
            roles[i + 1].append(("end", pair))
            linked.update(((i, "right"), (i + 1, "left")))
    for i, q in enumerate(quantities):
        # The other endpoint may be unsupported. Keep that uncertainty
        # local to the adjacent quantity, including open-ended intervals.
        for side, token in (("left", text[:q.start].rstrip()[-1:]),
                            ("right", text[q.end:].lstrip()[:1])):
            if (i, side) in linked:
                continue
            # An isolated Latin x may be the end of a word such as "max".
            # The lexer can suppress a number immediately after an ASCII x.
            multiplier = side == "right" and re.match(
                r"[\s()（）\[\]{}]*[xXｘＸ×*＊]\s*(?:[(（\[{]|[+−-]?(?:\d|[.]\d))", text[q.end:])
            if multiplier:
                roles[i].append(("unresolved-product", "".join(text[q.end:].split())))
            elif range_symbol(token) or (token in _ARITHMETIC and token not in "xXｘＸ"):
                roles[i].append(("unresolved", text))
    return roles


# Longest semantic units first. In particular a negative comparison is one
# operator, not an affirmative threshold followed by an unrelated denial.
_PREFIX = {
    "CEILING": r"최대|상한",
    "FLOOR": r"최소|하한|적어도",
    "APPROX": r"(?<![가-힣])(?:대략(?:적으로|적)?|약|거의|근사치로)",
}
_SUFFIX = {
    "AT_MOST": r"(?:을|를)?\s*(?:넘|초과하)지\s*않|보다\s*(?:많|크|높)지\s*않|이하|이내",
    "AT_LEAST": r"(?:에)?\s*(?:미달하|미치지\s*못하)지\s*않|보다\s*(?:적|작|낮)지\s*않|이상",
    "LESS": r"(?:에\s*)?(?:못\s*미치|못\s*미친|못\s*미쳤|미치지\s*못|미달)"
            r"|보다\s*(?:더\s*)?(?:적|작|낮)|(?:을|를)?\s*밑(?:돌|돈|돌았)|미만",
    "GREATER": r"보다\s*(?:더\s*)?(?:많|크|높)|(?:을|를)?\s*(?:넘(?:는|었|어|는다)|웃(?:돌|돈)|초과)",
    "APPROX": r"정도|가량|수준|안팎|내외|가까이|남짓|선이다",
    "NEGATED": r"(?:이|가)?\s*(?:아니|아닌|아닐|아님|아닙)",
    "UNRESOLVED_COMPARISON": r"보다\s*[가-힣]+|에\s*못\s*[가-힣]+",
}


def _pattern(groups, terminator=""):
    return re.compile("(?:" + "|".join(f"(?P<{k}>{v})" for k, v in groups.items()) + ")" + terminator)


_BEFORE = _pattern(_PREFIX, r"\s*$")
_AFTER = _pattern(_SUFFIX)
# Only complete, present-tense predicates can be exchanged. In particular,
# do not collapse forecasts, double negation or a limit on a different noun.
_TERMINAL = _pattern({
    "LESS": r"보다\s*(?:적다|작다|낮다)|에\s*(?:못\s*미친다|미달한다)|[을를]\s*밑돈다",
    "GREATER": r"보다\s*(?:많다|크다|높다)|[을를]\s*(?:넘는다|웃돈다)",
    "AT_MOST": r"[을를]\s*(?:넘지|초과하지)\s*않는다|보다\s*많지\s*않다",
    "AT_LEAST": r"보다\s*적지\s*않다",
})
_CANONICAL = {"LESS": "미만", "GREATER": "초과", "AT_MOST": "이하", "AT_LEAST": "이상"}


def canonical_comparison(text, quantities):
    if len(quantities) != 1 or quantities[0].bound or condition(text):
        return text
    end = quantities[0].end
    comparison = _TERMINAL.fullmatch(text[end:].strip())
    if not comparison:
        return text
    return text[:end] + " " + _CANONICAL[comparison.lastgroup] + "이다"


def comparison_key(text, quantities):
    """A lossless prefix and typed amount for whole-predicate comparison."""
    if len(quantities) != 1 or condition(text):
        return None
    q = quantities[0]
    if q.bound or q.sign or not q.currency_code:
        return None
    tail = text[q.end:].strip().removesuffix(".").strip()
    match = _TERMINAL.fullmatch(tail)
    if match:
        tail = _CANONICAL[match.lastgroup] + "이다"
    if tail not in {word + "이다" for word in _CANONICAL.values()}:
        return None
    return text[:q.start].rstrip(), q.identity, tail
# Retain the event being conditioned on. A permit and financing are not
# interchangeable even if both use the same grammatical construction.
_CONDITIONS = _pattern({
    # A base amount and its adjustment form one proposition. Retain the
    # object (tax, fees, etc.), polarity and operation even without a
    # second numeric operand. Do not infer the net amount.
    "DEDUCTION": r"차감|공제|제외|삭감|감액|상계|원천징수|"
                 r"(?:[을를]\s*|\s+)(?:뺀|빼|뺐|제한(?=\s*(?:금액|액수|값))|제하고)",
    "ADDITION": r"가산|합산|증액|(?:[을를]\s*|\s+)(?:더한|더하|더해|더했|보탠|합친|포함한)",
    "EXCEPTION": r"없는\s*한|않는\s*한|아니면|제외하면|예외로|다만|단,\s",
    "PREREQUISITE": r"조건(?:으로|부|하에|이|인)|전제(?:로|하에)|한하여|한해서|에\s*따라",
    "CONTINGENT": r"[가-힣]+(?:라면|다면|되면|하면|으면|일\s*때|될\s*때)|경우|(?<![가-힣])시(?=\s|,|$)",
})
_POLARITY = _pattern({
    "DENIAL": r"부인|사실무근|철회|취소|불허|무산",
    "ABSENT": r"없[었는다고을음어지]|미승인|미확정|미체결|미지급",
    "NEGATIVE": r"않[았는다고을으며아]|못(?:했|하|한|해)|아니|아닌|아닐|아님|아닙|(?<![가-힣])안\s+(?=[가-힣])",
})


def _term(match):
    return Qualifier(match.lastgroup, "".join(match[0].split()))


def polarity(text):
    return tuple(_term(m) for m in _POLARITY.finditer(text))


_PARTITIVE = re.compile(r"\s*(?:중|가운데)(?:에서|에)?(?=$|[\s,\d])\s*,?\s*")


def bind_parts(text, quantities, roles):
    """Bind a numeric whole to its allocated part, including nested splits."""
    for i, whole in enumerate(quantities):
        marker = _PARTITIVE.match(text, whole.end)
        if not marker:
            continue
        if i + 1 == len(quantities):
            # A suppressed amount or a qualitative part is not the whole.
            roles[i].append(("unresolved-part", text[marker.end():].strip()))
            continue
        part = quantities[i + 1]
        label = text[marker.end():part.start].strip()
        relation = (whole.signal, label, part.signal)
        roles[i].append(("total", relation))
        roles[i + 1].append(("part", relation))


def condition(text):
    """Return an event-preserving guard, or None for unconditional prose."""
    markers = tuple(_term(m) for m in _CONDITIONS.finditer(text))
    if markers:
        return markers
    return None


_TAX = r"(?:부가(?:가치)?세|VAT|세금)\s*(?:별도|미포함|불포함|제외|포함)"
_TAX_AFTER = re.compile(r"\s*[(（\[]?\s*(" + _TAX + r")", re.I)
_TAX_BEFORE = re.compile(r"(" + _TAX + r")\s*[)）\]]?\s*$", re.I)
_RATIO = re.compile(r"\s*대비\s*(?:약\s*)?[\d,.]+\s*(?:%|퍼센트|배)")


def operators(text, quantities):
    """Bind left and right modifiers to their own numeric occurrence."""
    guards = condition(text)
    # Preserve conditions and adjustment arguments as a unit. Replace only
    # recognized spans, not arbitrary digits.
    event = None
    if guards:
        pieces, start = [], 0
        for q in quantities:
            pieces.extend((text[start:q.start], " ", q.signal, " "))
            start = q.end
        pieces.append(text[start:])
        event = (guards, " ".join("".join(pieces).split()))
    for i, q in enumerate(quantities):
        left = quantities[i - 1].end if i else 0
        right = quantities[i + 1].start if i + 1 < len(quantities) else len(text)
        prefix = _BEFORE.search(text, left, q.start)
        suffix = _AFTER.match(text[q.end:right].lstrip())
        terms = [_term(m) for m in (prefix, suffix) if m]
        if q.currency_code or q.currency_symbol:
            before = _TAX_BEFORE.search(text[left:q.start])
            after = _TAX_AFTER.match(text[q.end:right])
            for tax in (before, after):
                if tax:
                    terms.append(Qualifier("TAX", "".join(tax[1].upper().split())))
            ratio = _RATIO.match(text, q.end)
            if ratio:
                terms.append(Qualifier("BASIS", "".join(ratio[0].split())))
        yield (tuple(terms), event)
