"""Occurrence-level checks on cited Korean facts. Never confer approval."""
from bisect import bisect_right
from dataclasses import dataclass
import re

from validation_scripts import content_semantic_atoms as atoms
from validation_scripts import korean_quantity_context as ko
from validation_scripts.period_facts import PERIOD, period_key, bind_period_facts

# Split only at coordination boundaries, never at thousands separators.
_JOIN = re.compile(r"\s+(?:및|그리고|반면)\s+|(?:이고|이며|였고|지만|했고|하고|됐고)\s+|,\s+")
_TOPIC = re.compile(r"^\s*(?P<label>[A-Za-z가-힣0-9·_-]+(?:\s+[A-Za-z가-힣0-9·_-]+){0,5}?)[은는이가](?=\s|$)")
_BARE_LABEL = re.compile(
    r"(?P<label>[A-Za-z가-힣0-9·_-]+(?:\s+[A-Za-z가-힣0-9·_-]+){0,4}?\s*"
    r"(?:사|공장|사업장|설비|발전소|저장소|액|량|금))"
)
# An explicit separator identifies a topic without a particle. A bare
# Korean heading can also be outside the vocabulary of known units/metrics.
_HEADING = re.compile(r"(?P<label>[^:：\r\n]{1,100}?)\s*[:：]")
_NOUN = re.compile(r"(?P<label>[가-힣]{2,}(?:\s+[가-힣]+){0,5})")
_ROLE = re.compile(r"총액|총계|합계|합산|누계|누적|평균|증가액|감소액|증감액|배분액|부분액|잔액|순증|순감|(?<![가-힣])총(?=\s|\d|$)")
_EVENT = re.compile(r"증가|감소|늘었|줄었|투자했|집행|완료|실적|예정|계획|목표|전망|추정|미확정|미승인|미집행|취소|철회|승인")
_INTRO = re.compile(r"^(?:또한|한편|아울러|그리고)\s+")


@dataclass(frozen=True)
class Fact:
    sentence: str
    start: int
    end: int
    signal: str
    label: str
    periods: tuple
    events: tuple
    negative: tuple
    conditions: tuple
    roles: tuple
    peers: tuple

    def context(self):
        return (self.label, self.periods, self.events, self.negative,
                self.conditions, self.roles, self.peers)


def facts(sentence):
    observations = atoms.quantitative_observations(sentence)
    if not observations:
        return ()
    pairs = {f.value.end: f for f in bind_period_facts(sentence, allow_single=True)}
    if pairs:
        # Some month numerals are scalar-looking tokens, never independent facts.
        observations = tuple(f.value for f in pairs.values())
    boundaries = [0]
    ends = [q.end for q in observations]
    for join in _JOIN.finditer(sentence):
        # A connector can occur between two labels before the first value.
        if bisect_right(ends, join.start()) > bisect_right(ends, boundaries[-1]):
            boundaries.append(join.end())
    result = []
    relations = [[] for _ in observations]
    ko.bind_parts(sentence, observations, relations)
    if "각각" in sentence and len(observations) > 1:
        # Positional lists are not freely reorderable. Keep labels and values
        # together even if a conjunction separates the values.
        prefix = " ".join(sentence[:observations[0].start].split())
        for index, role in enumerate(relations):
            role.append(("respectively", prefix, index, len(observations)))
    for i, q in enumerate(observations):
        pos = bisect_right(boundaries, q.end - 1) - 1
        start = boundaries[pos]
        end = boundaries[pos + 1] if pos + 1 < len(boundaries) else len(sentence)
        first = observations[bisect_right(ends, start)]
        prefix = _INTRO.sub("", sentence[start:first.start].strip())
        pair = pairs.get(q.end)
        # Periods have a separate comparison axis, regardless of word order.
        topic = pair.subject_metric if pair else PERIOD.sub(" ", prefix).strip()
        label = (_HEADING.fullmatch(topic) or _TOPIC.match(topic)
                 or _BARE_LABEL.fullmatch(topic) or _NOUN.fullmatch(topic))
        local = sentence[start:end]
        if pair:
            local = pair.subject_metric + " " + sentence[pair.period_span[0]:pair.value.end]
        # A role on a neighboring value must not migrate to this one.
        left = max(start, observations[i - 1].end if i else 0)
        right = min(end, observations[i + 1].start if i + 1 < len(observations) else end)
        roles = tuple(_ROLE.findall(pair.subject_metric if pair else sentence[left:q.start]))
        if len(observations) > 1 and i and sentence[observations[i - 1].end:q.start].strip() == "에서":
            direction = _EVENT.search(sentence[q.end:right])
            if direction:
                relations[i].append(("change", observations[i - 1].signal, direction[0]))
        result.append(Fact(
            sentence, q.start, q.end, q.signal,
            " ".join(label["label"].split()) if label else "",
            tuple(period_key(m) for m in PERIOD.finditer(local)),
            tuple(_EVENT.findall(local)), tuple(ko.polarity(local)),
            tuple(ko.condition(local) or ()), roles, tuple(relations[i]),
        ))
    return tuple(result)


def mismatch(claims, evidence):
    """Supplement existing coverage, polarity, quantity and provenance checks."""
    by_signal = {}
    checked = {}

    def verified(fact):
        if fact.sentence not in checked:
            checked[fact.sentence] = set(facts(fact.sentence))
        return fact in checked[fact.sentence]

    for group in evidence:
        multiple = len({fact.label for fact in group if fact.label}) > 1
        for fact in group:
            by_signal.setdefault(fact.signal, []).append((fact, len(group), multiple))
    for group in claims:
        # Specific assertions consume their own evidence before generic ones.
        for fact in sorted(group, key=lambda value: not value.label):
            if fact.signal not in by_signal:
                continue  # Missing signals belong to the coverage contract.
            candidates = by_signal[fact.signal]
            for idx, (source, size, multiple) in enumerate(candidates):
                if size > 1 and source.periods and source.label and not fact.label:
                    continue
                if multiple and (not fact.label or not source.label):
                    continue
                # Compare explicit topics even when neither is in a dictionary.
                if fact.label and source.label and fact.label != source.label:
                    continue
                if fact.roles != source.roles:
                    continue
                if fact.label and source.label and fact.periods != source.periods:
                    continue
                if size > 1 or len(group) > 1 or (fact.label and source.label):
                    # A lone final value may still be supported by a completed change.
                    if len(group) == 1 and any(r[0] == "change" for r in source.peers):
                        if verified(source) and verified(fact):
                            candidates.pop(idx)
                            break
                        continue
                    if (fact.events, fact.negative, fact.conditions, fact.peers) != (
                            source.events, source.negative, source.conditions, source.peers):
                        continue
                if verified(source) and verified(fact):
                    candidates.pop(idx)
                    break
            else:
                return fact, tuple(s.context() for s, _, _ in candidates)
    return None
