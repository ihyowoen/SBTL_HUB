"""Bounded Korean proposition analysis for the 0.6 evidence checks.

A typed observation can require review but never establishes source authority.
Keep a lexical qualifier as well as its family: 'maximum' and 'not above'
need not express the same assertion. Offsets refer to the comparison text.
"""
import re
import unicodedata
from decimal import Decimal
from typing import NamedTuple


class Qualifier(NamedTuple):
    family: str
    wording: str
    # Unary operators between this qualifier and its numeric observation,
    # in inside-out order. Unsigned parentheses do not change its meaning.
    crossed_signs: tuple[str, ...] = ()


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


_SIGNS = {**dict.fromkeys("-−－﹣", "-"), **dict.fromkeys("+＋﹢", "+")}
AMOUNT_LOOKAHEAD = r"(?=[\s(（\[{" + re.escape("".join(_SIGNS)) + r"]*\d)"
_ARITHMETIC = {
    **dict.fromkeys("×*∗＊✕✖⋅·∙⨉⨯xXｘＸ", "multiply"),
    **dict.fromkeys("÷/／∕⁄", "divide"),
    **{symbol: "add" if sign == "+" else "subtract" for symbol, sign in _SIGNS.items()},
}


# Use the same inventory as the binary parser even when the lexer cannot
# produce a second operand. Require an argument after ambiguous Latin x.
_GROUP_OPERATOR = re.compile(
    r"[\s()（）\[\]{}]*[" + re.escape("".join(_ARITHMETIC)) + r"]"
    r"[\s" + re.escape("".join(_SIGNS)) + r"]*(?:[(（\[{]|\d|[.]\d)"
)


def symbolic_roles(text, quantities):
    """Keep ranges and ordered operands attached without evaluating math."""
    roles = [[] for _ in quantities]
    linked = set()
    edges = {}
    for i, (left, right) in enumerate(zip(quantities, quantities[1:])):
        separator = text[left.end:right.start].strip()
        # The numeric lexer may own the right-hand sign or approximation.
        if not separator and (right.sign or right.bound):
            separator = right.raw.lstrip()[:1]
        # The lexer can absorb ASCII x as a unit even before a grouped
        # or qualified argument. Restore it only for an operand boundary.
        if left.unit == "x" and (not separator or _QUALIFIED_OPERATION.fullmatch("x" + separator)):
            separator = "x" + separator
        # Group delimiters may close the first operand, open the next,
        # or surround an operator and its argument. Keep the operand order.
        grouped = separator.strip("()（）[]{} \t\r\n")
        # A bare dash keeps its interval semantics. Inside a grouped
        # expression the same sign must participate in the operand chain.
        operator = None if range_symbol(separator) else _ARITHMETIC.get(grouped)
        # Storage specifications conventionally pair a power rating and
        # an energy rating with a slash, e.g. 10 MW / 40 MWh.
        if separator in ("/", "／") and (
            (left.unit in ("mw", "gw") and right.unit in ("kwh", "mwh", "gwh"))
            or (right.unit in ("mw", "gw") and left.unit in ("kwh", "mwh", "gwh"))
        ):
            linked.update(((i, "right"), (i + 1, "left")))
            continue
        if operator:
            edges[i] = (operator, "".join(separator.split()).replace(grouped, "@"))
            expression = (left.signal, operator, right.signal)
            roles[i].append(("lhs", expression))
            roles[i + 1].append(("rhs", expression))
            linked.update(((i, "right"), (i + 1, "left")))
            continue
        # A signed or qualified argument can hide the operator from either
        # endpoint. Bind both observations and the intervening syntax without
        # evaluating the expression or retaining the original number spelling.
        if _QUALIFIED_OPERATION.fullmatch(separator):
            syntax = "".join(separator.split())
            pair = (left.signal, syntax, right.signal)
            roles[i].append(("lhs", pair))
            roles[i + 1].append(("rhs", pair))
            edges[i] = ("qualified", syntax)
            linked.update(((i, "right"), (i + 1, "left")))
            continue
        # Parse the interval delimiter separately from the second endpoint.
        # Retain its signs and modifiers even when the lexer sees a scalar.
        family = range_symbol(grouped[:1])
        argument = grouped[1:]
        if family and (not argument or _ARGUMENT_PREFIX.fullmatch(argument)):
            # Preserve both sides of the delimiter. A closing wrapper before
            # the interval limits an enclosing sign to the first endpoint.
            before, _, after = separator.partition(grouped[0])
            scope = tuple("".join(_SIGNS.get(c, c) for c in part if not c.isspace())
                          for part in (before, after))
            pair = (left.signal, family, right.signal, scope)
            roles[i].append(("start", pair))
            roles[i + 1].append(("end", pair))
            linked.update(((i, "right"), (i + 1, "left")))
    # Pairwise arithmetic alone cannot distinguish (a / b) * c from
    # a / (b * c). Bind the complete chain and delimiter positions.
    for start in edges:
        if start - 1 in edges or start + 1 not in edges:
            continue
        end = start
        while end in edges:
            end += 1
        chain = (tuple(q.signal for q in quantities[start:end + 1]),
                 tuple(edges[j] for j in range(start, end)))
        for j in range(start, end + 1):
            roles[j].append(("expression", j - start, chain))
    for i, q in enumerate(quantities):
        # A sign can govern the whole group, including a product. Preserve
        # the delimiter scope so -(a + b) cannot turn into -(a) + b.
        if (i, "left") not in linked:
            pos = q.start
            wrappers = []
            signed_group = False
            modifiers = []
            # Walk the entire prefix inside out. A signed group can itself
            # be the argument of a second unary operator.
            while pos:
                char = text[pos - 1]
                if char in _PAIRS:
                    wrappers.append(char)
                elif (char in _SIGNS or char in "<>≤≥") and (wrappers or signed_group or modifiers):
                    signed_group = True
                    roles[i].append(("unary", _SIGNS.get(char, char), tuple(wrappers),
                                     tuple(modifiers), edges.get(i)))
                    modifiers.clear()
                    wrappers.clear()
                elif not char.isspace():
                    # Reuse the qualifier grammar without erasing its scope.
                    marker = _BEFORE.search(text, quantities[i - 1].end if i else 0, pos)
                    if not marker:
                        break
                    modifiers.append(_term(marker))
                    pos = marker.start()
                    continue
                pos -= 1
        # The other endpoint may be unsupported. Keep that uncertainty
        # local to the adjacent quantity, including open-ended intervals.
        for side, token in (("left", text[:q.start].rstrip()[-1:]),
                            ("right", text[q.end:].lstrip()[:1])):
            if (i, side) in linked:
                continue
            if side == "right" and _GROUP_OPERATOR.match(text, q.end):
                roles[i].append(("unresolved-operator", "".join(text[q.end:].split())))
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
_ARGUMENT_PREFIX = re.compile(
    r"(?:[\s(（\[{" + re.escape("".join(_SIGNS)) + r"]|" + "|".join(_PREFIX.values()) + r")+"
)
_QUALIFIED_OPERATION = re.compile(
    r"[\s)）\]}]*[" + re.escape("".join(_ARITHMETIC)) + r"]" + _ARGUMENT_PREFIX.pattern
)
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


def _term(match, crossed_signs=()):
    return Qualifier(match.lastgroup, "".join(match[0].split()), crossed_signs)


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


_TAX = r"(?:부가(?:가치)?세|VAT|세금)\s*(?:[은는이가]\s*)?(?:별도|미포함|불포함|제외|포함)"
_TAX_AFTER = re.compile(r"\s*[(（\[]?\s*(" + _TAX + r")", re.I)
_TAX_BEFORE = re.compile(r"(" + _TAX + r")\s*[)）\]]?\s*$", re.I)
RECURRENCE = re.compile(
    r"(?<![가-힣])(?:매\s*(?:분기|반기|주|월|달|일|년|년말)|격\s*(?:주|월|일)|"
    r"(?:분기|월|주|일|해)마다|주간|분기별|주당|월별|매주간|주별|매해)(?=\s|\d|$|마다|에|씩)"
)

_FACTOR_LINK = re.compile(r"\s*(?:의|중|대비)\s*")
_FACTOR_MODIFIER = re.compile(r"(?:약|대략|거의|최대|최소)\s*")
_FACTOR = re.compile(
    r"(?:절반|반액|반(?!도체)|일부분|일부|일정\s*비율|"
    r"(?:\d+(?:,\d{3})*(?:\.\d+)?|한|두|세|네|몇)\s*(?:분의\s*\d+|[/⁄]\s*\d+|%|퍼센트|배))"
)


_PAIRS = {"(": ")", "（": "）", "[": "]", "{": "}"}


# A recognized postscript is separate from the predicate it qualifies.
_CAVEAT = (r"잠정(?:치|값|액)?|추정(?:치|값|액)?|추산(?:치|액)?|미확정|가안|초안|"
           r"확정\s*전|확정(?:치|값)?[이가]\s*아니|세전|세후|부가세\s*별도")
FOLLOWUP = re.compile(
    r"(?:(?:단|다만|참고로)[,，]?\s*)?(?:(?:이|해당|위)\s*(?:금액|수치|값)[은는]\s*)?"
    r"(?P<note>" + _CAVEAT + r")(?:이다|입니다|다|임)?"
)
_ATTACHED = re.compile(r"[(（](?P<note>" + _CAVEAT + r"|변경될 수 있다)[)）]$")


def split_caveat(text):
    predicate = text.strip()
    notes = []
    while (match := _ATTACHED.search(predicate)):
        notes.append(match["note"])
        predicate = predicate[:match.start()].rstrip()
    return predicate, tuple(reversed(notes))


def metric_name(name):
    """Canonicalize a metric token in a comparison key, never its source span."""
    return re.sub(r"(?<![가-힣A-Za-z])매출액(?=[은는이가도의을를과와에만]|[^가-힣]|$)", "매출", name)


# A completed action can cite a basis before or after its actor. Preserve
# contingent outcomes, variable amounts and anything with a second predicate.
_BASIS = re.compile(
    r"^(?P<actor>(?:[\w·-]+\s+){0,4}?[\w·-]+[은는이가]\s+)?"
    r"(?P<basis>(?:[가-힣A-Za-z·-]+\s+){0,5}?[가-힣A-Za-z·-]+)에\s*따라\s+"
)
# Require evidence of a document or a recorded decision. An unfamiliar
# basis may be a pricing variable even in a past-tense statement.
_DOCUMENTARY = re.compile(
    r"(?:계약서?|협약서?|약정서?|조약|규약|협정|합의서?|결의|결정|의결|방침|지침|정관|규정|법률?|법령|시행령|"
    r"조례|명령|판결|협의|공시|각서|규칙|MOU|MOA|NDA)$", re.I
)
_VARIABLE_BASIS = re.compile(
    r"여부|결과|경우|조건|전제|가능|변동|변화|성과|실적|기준|비율|환율|가격|수량|규모|단가|"
    r"승인|허가|동의|인가|한도|금액|일정|달성|충족|미확정|예정|검토|예상|따라"
)


def realized_action(text):
    if not re.search(r"(?:했다|하였다|됐다|되었다)[.]?$", text):
        return text
    m = _BASIS.match(text)
    if (not m or not _DOCUMENTARY.search(m["basis"]) or _VARIABLE_BASIS.search(m["basis"])
            or condition(m["basis"]) or polarity(m["basis"])):
        return text
    action = (m["actor"] or "") + text[m.end():]
    if condition(action) or polarity(action) or not re.search(r"\d", action):
        return text
    return action


_KO_COMPLETED_CHANGE = re.compile(
    r"(?:으)?로\s*(?P<verb>늘었다|증가했다|증가하였다|줄었다|감소했다|감소하였다)$"
)

def completed_change(left, right, suffix):
    """Only a completed, directionally consistent change releases the final value."""
    predicate, _ = split_caveat(suffix)
    match = _KO_COMPLETED_CHANGE.fullmatch(predicate)
    if (not match or left.bound or right.bound or left.sign or right.sign
            or left.identity[3:] != right.identity[3:]):
        return False
    old, new = Decimal(left.number), Decimal(right.number)
    if match["verb"].startswith(("늘", "증가")):
        return old < new
    return old > new


# Semantic axes used for diagnostics. Unclassified attached text stays in
# the comparison as opaque wording; only identical wording can reuse it.
_SCOPE = _pattern({
    "RATE": r"하루|한달|한해|일일|일간|매일|일당|건당|대당|인당|개당|회당",
    "BOUND": r"한도|한계|상한|하한|최고|최저|이내",
    "ESTIMATE": r"전후|상당|어림|추산|추정|예상|잠정|가정|추측|추계|예측",
    "ATTRIBUTION": r"알려|전해|보도|관측|주장|거론",
    "BASIS": r"세전|세후|별도|포함|제외|기준|환산",
})


class ScopeTerm(NamedTuple):
    position: str
    family: str
    wording: str


def scope_terms(before, after, heading=""):
    result = []
    # A bare noun may itself be a qualifier ("하루 3억원"). Retain
    # recognized modifiers even if the other side has no explicit label.
    for m in _SCOPE.finditer(heading):
        result.append(ScopeTerm("heading", m.lastgroup, m[0]))
    for side, text in (("before", before), ("after", after)):
        # Use the same token identity as Fact.recurrence and _ko_signature.
        text = RECURRENCE.sub(lambda m: "".join(m[0].split()), text)
        wording = " ".join(text.split()).strip("()（）[]{} ")
        # Preserve unknown annotations in any script as opaque evidence.
        if not any(ch.isalpha() for ch in wording):
            continue
        match = _SCOPE.search(wording)
        result.append(ScopeTerm(side, match.lastgroup if match else "UNRESOLVED", metric_name(wording)))
    return tuple(result)


def amount_context(text, q, lower, upper):
    """Walk from one observation outward, preserving modifiers at each layer."""
    start, end = q.start, q.end
    prefixes, suffixes = [], []
    signs = []
    while True:
        # A qualifier may sit between the number and a delimiter or between
        # two groups. Keep its wording and order before looking further out.
        while (prefix := _BEFORE.search(text, lower, start)):
            prefixes.append(_term(prefix, tuple(signs)))
            start = prefix.start()
        left, right = start, end
        while left > lower and text[left - 1].isspace():
            left -= 1
        while right < upper and text[right].isspace():
            right += 1
        while (suffix := _AFTER.match(text, right, upper)):
            suffixes.append(_term(suffix, tuple(signs)))
            end = right = suffix.end()
            while right < upper and text[right].isspace():
                right += 1
        if left <= lower or right >= upper or _PAIRS.get(text[left - 1]) != text[right]:
            return start, end, prefixes[::-1] + suffixes
        start, end = left - 1, right + 1
        # Only cross a sign after matching its complete argument.
        while start > lower:
            pos = start
            while pos > lower and text[pos - 1].isspace():
                pos -= 1
            if pos <= lower or text[pos - 1] not in _SIGNS:
                break
            signs.append(_SIGNS[text[pos - 1]])
            start = pos - 1


def amount_span(text, q):
    return amount_context(text, q, 0, len(text))[:2]


def basis_identity(text, quantities, i):
    """Use the same percentage signal as scalar coverage and shared allocation."""
    _, end = amount_span(text, quantities[i])
    link = _FACTOR_LINK.match(text, end)
    if not link:
        return None
    pos = link.end()
    closing = []
    modifier = None
    signs = []
    while pos < len(text):
        if text[pos] in _PAIRS:
            closing.append(_PAIRS[text[pos]])
            pos += 1
        elif text[pos] in _SIGNS:
            signs.append((pos, _SIGNS[text[pos]]))
            pos += 1
        elif text[pos].isspace():
            pos += 1
        elif not modifier and (modifier := _FACTOR_MODIFIER.match(text, pos)):
            pos = modifier.end()
        else:
            break
    factor = _FACTOR.match(text, pos)
    if not factor:
        # Never free the basis when a grouped or signed argument is opaque.
        return "unresolved|" + text[end:] if closing or signs else None
    tail = factor.end()
    for expected in reversed(closing):
        while tail < len(text) and text[tail].isspace():
            tail += 1
        if not text.startswith(expected, tail):
            return "unresolved|" + text[end:]
        tail += 1
    prefix = link[0].strip() + (modifier[0].strip() if modifier else "")
    if i + 1 < len(quantities):
        value = quantities[i + 1]
        # Raw observations may include leading whitespace.
        start = value.start + len(value.raw) - len(value.raw.lstrip())
        if value.end <= factor.end() and start >= (signs[-1][0] if signs else pos):
            # A directly attached sign is already part of the signal.
            prefix += "".join(sign for offset, sign in signs if offset < start)
            prefix += "".join(text[pos:start].split())
            suffix = "".join(text[value.end:factor.end()].split())
            return prefix + "|" + value.signal + suffix
    return prefix + "".join(sign for _, sign in signs) + "".join(factor[0].split())


def operators(text, quantities):
    for _, _, terms, event in scoped_operators(text, quantities):
        yield terms, event


def scoped_operators(text, quantities):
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
        start, end, terms = amount_context(text, q, left, right)
        if q.currency_code or q.currency_symbol:
            before = _TAX_BEFORE.search(text[left:start])
            tail = text[end:right]
            after = _TAX_AFTER.match(tail)
            # A completed change may carry the same tax note as its
            # projected destination. Consume it only after typing the note.
            predicate, notes = split_caveat(tail)
            if not predicate and len(notes) > 1:
                # Compare the complete ordered annotation sequence as scope.
                after = None
            projected_tax = (_TAX_AFTER.fullmatch(notes[0]) if len(notes) == 1 and i
                             and text[left:q.start].strip() == "에서"
                             and completed_change(quantities[i - 1], q, tail) else None)
            for tax in (before, after, projected_tax):
                if tax:
                    wording = "".join(tax[1].upper().split())
                    terms.append(Qualifier("TAX", re.sub(r"(?<=[세금T])[은는이가]", "", wording)))
            ratio = basis_identity(text, quantities, i)
            if ratio:
                terms.append(Qualifier("BASIS", ratio))
            # Tax is already typed. Do not compare its surface particles
            # again as unparsed text, or lose adjacent unparsed conditions.
            if before:
                start = left + before.start()
            if projected_tax:
                end = right
            elif after:
                end += after.end()
        yield start, end, tuple(terms), event
