"""Occurrence-level checks on cited Korean facts. Never confer approval."""
from bisect import bisect_right
from dataclasses import dataclass, replace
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
    operands: tuple
    peers: tuple
    qualifiers: tuple
    recurrence: tuple
    scope: tuple

    def context(self):
        return (self.label, self.periods, self.events, self.negative,
                self.conditions, self.roles, self.operands, self.peers, self.qualifiers,
                self.recurrence, self.scope)


# Keep the material left after parsing a labeled value. A missing dictionary
# entry is not evidence that an unfamiliar limitation can safely be dropped.
_ENDING = re.compile(r"(?:입니다|이다|이며|이고|입니다만|및|그리고|반면|[,，])$")


def _scope(sentence, q, left, right, start, end, label, pair, previous):
    before = ""
    if not pair and previous is None:
        # Strip only the recognized label, not the qualifiers following it.
        head = PERIOD.sub(" ", _INTRO.sub("", sentence[left:start].strip())).strip()
        before = head[len(label[0]):] if label and head.startswith(label[0]) else head
    tail = sentence[end:right].strip()
    tail = _ENDING.sub("", tail).strip()
    if (previous and sentence[previous.end:q.start].strip() == "에서"
            and ko.completed_change(previous, q, tail)):
        _, notes = ko.split_caveat(tail)
        tail = "".join(f"({note})" for note in notes)
    return ko.scope_terms(before, tail, label["label"] if label else "")


def has_topic(text):
    return bool(_TOPIC.match(text.strip()) or _HEADING.match(text.strip()))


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
    # Keep symbolic operands distinct from scalar slots, even for a single
    # operation and even when the change-of-value exception applies.
    symbolic = ko.symbolic_roles(sentence, observations)
    if "각각" in sentence and len(observations) > 1:
        # Positional lists are not freely reorderable. Keep labels and values
        # together even if a conjunction separates the values.
        prefix = " ".join(sentence[:observations[0].start].split())
        for index, role in enumerate(relations):
            role.append(("respectively", prefix, index, len(observations)))
    modifiers = ko.scoped_operators(sentence, observations)
    for i, (q, (inner_start, inner_end, qualifiers, _)) in enumerate(zip(observations, modifiers, strict=True)):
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
        if pair and i + 1 < len(observations):
            # Only the all-or-nothing period parser can establish this cut.
            right = min(right, pairs[observations[i + 1].end].period_span[0])
        roles = tuple(_ROLE.findall(pair.subject_metric if pair else sentence[left:q.start]))
        if len(observations) > 1 and i and sentence[observations[i - 1].end:q.start].strip() == "에서":
            direction = _EVENT.search(sentence[q.end:right])
            if direction:
                relations[i].append(("change", observations[i - 1].signal, direction[0]))
        result.append(Fact(
            sentence, q.start, q.end, q.signal,
            ko.metric_name(" ".join(label["label"].split())) if label else "",
            tuple(period_key(m) for m in PERIOD.finditer(local)),
            tuple(_EVENT.findall(local)), tuple(ko.polarity(local)),
            tuple(ko.condition(local) or ()), roles,
            tuple(symbolic[i]),
            tuple(relations[i]), qualifiers,
            tuple("".join(m[0].split()) for m in ko.RECURRENCE.finditer(local)),
            _scope(sentence, q, left, right, inner_start, inner_end, label, pair,
                   observations[i - 1] if q.start != first.start else None),
        ))
    return tuple(result)


def _compatible(fact, count, source, size, multiple):
    if size > 1 and source.periods and source.label and not fact.label:
        return False
    if multiple and (not fact.label or not source.label):
        return False
    if fact.label and source.label and fact.label != source.label:
        return False
    if fact.scope != source.scope:
        return False
    if fact.operands != source.operands:
        return False
    if (fact.roles, fact.qualifiers, fact.recurrence) != (source.roles, source.qualifiers, source.recurrence):
        return False
    if fact.label and source.label and fact.periods != source.periods:
        return False
    if size > 1 or count > 1 or (fact.label and source.label):
        if count == 1 and any(r[0] == "change" for r in source.peers):
            return True
        return (fact.events, fact.negative, fact.conditions, fact.peers) == (
            source.events, source.negative, source.conditions, source.peers)
    return True


def mismatch_category(fact, candidates):
    """Contradiction requires an explicit conflict in every matching context."""
    if not fact.label or len(fact.scope) != 1:
        return "EDITORIAL_REVIEW"
    term = fact.scope[0]
    opposite = {"세전": "세후", "세후": "세전"}.get(term.wording)
    if not opposite:
        return "EDITORIAL_REVIEW"
    expected = replace(fact, scope=(term._replace(wording=opposite),)).context()
    if candidates and all(candidate == expected for candidate in candidates):
        return "FACT_CONTRADICTION"
    return "EDITORIAL_REVIEW"


def _assign(options):
    """Injective matching. Reassign flexible claims before denying a narrow one."""
    owners = {}
    for root in sorted(range(len(options)), key=lambda i: len(options[i])):
        queue = [root]
        parent = {root: None}
        for current in queue:
            for slot in options[current]:
                if slot not in owners:
                    while True:
                        owners[slot] = current
                        if current == root:
                            break
                        current, slot = parent[current]
                    break
                previous = owners[slot]
                if previous not in parent:
                    parent[previous] = current, slot
                    queue.append(previous)
            else:
                continue
            break
        else:
            return root
    return None


def allocation_conflict(requests):
    """Each field supplies only authorized quotes, keyed by stable source and quote index."""
    checked = {}
    options, details = [], []

    def verified(fact):
        if fact.sentence not in checked:
            checked[fact.sentence] = set(facts(fact.sentence))
        return fact in checked[fact.sentence]

    for field, claims, evidence in requests:
        by_signal = {}
        for key, groups in evidence:
            position = 0
            for group in groups:
                multiple = len({f.label for f in group if f.label}) > 1
                for source in group:
                    slot = (key, position)
                    position += 1
                    by_signal.setdefault(source.signal, []).append((slot, source, len(group), multiple))
        for group in claims:
            for fact in group:
                candidates = by_signal.get(fact.signal)
                if not candidates:
                    continue  # The scalar coverage contract handles missing signals.
                options.append([slot for slot, source, size, multiple in candidates
                                if _compatible(fact, len(group), source, size, multiple)
                                and verified(source) and verified(fact)])
                details.append((field, fact, candidates))
    failed = _assign(options)
    if failed is not None:
        field, fact, candidates = details[failed]
        return field, fact, tuple(s.context() for _, s, _, _ in candidates)
    return None


def mismatch(claims, evidence):
    conflict = allocation_conflict([(None, claims, [(None, evidence)])])
    return conflict[1:] if conflict else None
