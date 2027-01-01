"""Bind explicit period/value lists without moving or reparsing source text."""
from dataclasses import dataclass
import re

from validation_scripts.content_semantic_atoms import QuantityObservation, quantitative_observations

_KO_SUBYEAR = r"(?:[1-4]\s*분기|(?:1[0-2]|0?[1-9])\s*월|상반기|하반기)"
PERIOD = re.compile(
    rf"(?:(?<!\d)\d{{4}}\s*년(?:도)?|지난해|올해|내년|작년|금년)(?:\s*{_KO_SUBYEAR})?"
    rf"|(?<!\d){_KO_SUBYEAR}"
)
def period_key(date):
    return re.sub(r"(?<=\d)년도", "년", re.sub(r"\s+", "", date[0]))


@dataclass(frozen=True)
class PeriodFact:
    # Spans are local to the normalized sentence, never offsets in raw HTML.
    subject_metric: str
    period: str
    period_span: tuple[int, int]
    value: QuantityObservation
    temporal: tuple[QuantityObservation, ...]

    def observations(self):
        for q in self.temporal:
            yield q, (self.subject_metric, self.period, "date")
        yield self.value, (self.subject_metric, self.period, "value")


def bind_period_facts(sentence, *, allow_single=False):
    """All or nothing. Leave ambiguous, qualified or incomplete lists to guards."""
    dates = list(PERIOD.finditer(sentence))
    if len(dates) < (1 if allow_single else 2):
        return ()
    labels = tuple(map(period_key, dates))
    if len(set(labels)) != len(dates):
        return ()
    scope = " ".join(sentence[:dates[0].start()].split())
    if not re.fullmatch(r"(?:[A-Za-z가-힣]+ )*[가-힣]+[은는이가]", scope):
        return ()
    quantities = quantitative_observations(sentence, include_temporal=True)
    facts = []
    cursor = 0
    for i, (date, label) in enumerate(zip(dates, labels, strict=True)):
        first = cursor
        while cursor < len(quantities) and quantities[cursor].end <= date.end():
            q = quantities[cursor]
            if q.start < date.start() and sentence[q.start:date.start()].strip():
                return ()
            cursor += 1
        if cursor == len(quantities):
            return ()
        value = quantities[cursor]
        if (value.start < date.end() or sentence[date.end():value.start].strip()
                or value.bound or value.sign or not (value.currency_code or value.unit)):
            return ()
        end = dates[i + 1].start() if i + 1 < len(dates) else len(sentence)
        if value.end > end:
            return ()
        allowed = ("및", "그리고", ",", "이고", "이며") if i + 1 < len(dates) else ("이다", "다", "입니다", "")
        if sentence[value.end:end].strip() not in allowed:
            return ()
        facts.append(PeriodFact(scope, label, date.span(), value, tuple(quantities[first:cursor])))
        cursor += 1
    return tuple(facts) if cursor == len(quantities) else ()
