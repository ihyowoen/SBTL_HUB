"""Shared, side-effect-free Prompt 0.6 contracts.

This module compares supplied observations; it is NOT a natural-language truth
oracle. Callers retain locked-version, upstream-authority and operation binding.
A local evidence snapshot cannot certify upstream provenance or publication.
"""
from __future__ import annotations

import json
from decimal import Decimal
import re
from dataclasses import dataclass
from typing import Mapping, Sequence

from validation_scripts import content_semantic_atoms as _semantic_atoms
from validation_scripts import korean_quantity_context as _ko
from validation_scripts import claim_fact_binding as _binding
from validation_scripts.period_facts import PERIOD as _KO_DATE, period_key as _period_key, bind_period_facts

VISIBLE_COPY_FIELDS = ("sub", "gate", "fact", "implication")

DENSITY_DIMENSIONS = (
    "prior_state",
    "changed_state",
    "quantitative_anchor",
    "boundary_or_uncertainty",
    "transmission_path",
    "next_watchpoint",
)

CONTENT_BASELINE_STRATEGY = "nearest_upstream_visible_copy_0.5_0.4_C"

PRESENTATION_HTML_TAG_RE = re.compile(
    r"</?(?:strong|b|em|i|u|mark|span|small|sub|sup)(?:\s+[^<>]*?)?\s*/?>",
    re.IGNORECASE,
)

def _nonempty_text(value):
    return isinstance(value,str) and bool(value.strip())

def _strip_paired_presentation_markup(text):
    # Strip syntactically paired emphasis/code markers only. Literal asterisks
    # such as "2 * 3" and rating symbols such as "A*" remain substantive text.
    if text.strip() in {"**","__","~~","`","*","_"}:
        return ""
    patterns = (
        r"\*\*(?=\S)(.+?)(?<=\S)\*\*",
        r"__(?=\S)(.+?)(?<=\S)__",
        r"`(?=\S)(.+?)(?<=\S)`",
        r"(?<!\w)\*(?=\S)(.+?)(?<=\S)\*(?!\w)",
        r"(?<!\w)_(?=\S)(.+?)(?<=\S)_(?!\w)",
    )
    previous=None
    while previous!=text:
        previous=text
        for pattern in patterns:
            text=re.sub(pattern,r"\1",text,flags=re.DOTALL)
    return text

def _presentation_labels(text):
    """Use link labels and presentation tags consistently on both sides."""
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    return PRESENTATION_HTML_TAG_RE.sub("", text)


def _normalize_text(value):
    if not isinstance(value,str):
        return value
    # Strip only known presentation-formatting tags. Do not use a generic
    # <...> regex because comparison expressions such as "<0.7%" or ">300"
    # are substantive visible copy.
    text = _presentation_labels(value)
    text=re.sub(r"^\s{0,3}#{1,6}\s+","",text)
    text=_strip_paired_presentation_markup(text)
    # Stored visible comparisons fold whitespace, but a wrapped operator
    # is not a bullet. Only strip a leading marker before presentation text.
    marker = re.match(r"^\s*[-+>]\s+", text)
    if marker and not _numeric_operand(text[marker.end():]):
        text = text[marker.end():]
    return " ".join(text.split())


def _numeric_operand(text):
    """Inspect the complete leading group, regardless of nesting or qualifiers."""
    if re.match(r"(?:[$€£¥₩]?\s*[.,]?\d|(?:USD|EUR|GBP|KRW|CNY|RMB|JPY|AUD|CAD|CHF|HKD|SGD)\b)", text, re.I):
        return True
    if not text or text[0] not in "([（{":
        return False
    depth = 0
    for char in text:
        if char.isdigit():
            return True
        if char in "([（{":
            depth += 1
        elif char in ")]）}":
            depth -= 1
            if not depth:
                return False
    return True  # An unterminated wrapper is not safe to strip.


def _open_amount(text):
    # A year, section number or date in a heading is not a left operand.
    line = text.rsplit("\n", 1)[-1].strip()
    values = _semantic_atoms.quantitative_observations(line)
    if not values:
        return False
    last = values[-1]
    return not line[last.end:].strip(" \t)]）}")


_PROSE = (r"(?=[^\W\d_])"
          r"(?!(?:USD|EUR|GBP|KRW|CNY|RMB|JPY|AUD|CAD|CHF|HKD|SGD)(?![A-Za-z]))")
_LIST_MARKER = re.compile(
    r"^[^\S\r\n]*[-+*][^\S\r\n]+" + _PROSE, re.IGNORECASE | re.MULTILINE,
)
_QUOTE_MARKER = re.compile(
    r"^[^\S\r\n]*(?:>[^\S\r\n]+)+(?:"
    + _PROSE + r"|(?=[-+*][^\S\r\n]+" + _PROSE + r"))", re.IGNORECASE | re.MULTILINE,
)


def _strip_quote_markers(text):
    # Preserve numeric comparisons such as "> 20 MW".
    return _QUOTE_MARKER.sub("", text)


def _claim_text(text):
    # Fold soft wraps inside an item only. Quoting is independent of listing.
    # Expose visible labels before deciding whether a line starts an item.
    text = _strip_paired_presentation_markup(_presentation_labels(text))
    text = _strip_quote_markers(text)
    parts = []
    for block in re.split(r"\n\n+", text):
        # Classify each marker locally. A wrapped operand can be followed
        # by a real list, and a tax label can introduce its own amount.
        start = 0
        listed = False
        for marker in _LIST_MARKER.finditer(block):
            preceding = block[start:marker.start()].rstrip()
            end = block.find("\n", marker.end())
            line = block[marker.end():end if end >= 0 else len(block)].strip()
            # A marked sibling starts another item. In unmarked prose
            # preserve a dangling operand unless it supplies its own fact.
            if (not listed and _open_amount(preceding)
                    and not (re.match(r"^.+?[은는]\s+", line) and _semantic_atoms.quantitative_observations(line))):
                continue
            listed = True
            parts.append(preceding)
            start = marker.end()
        parts.append(block[start:])
    result = []
    for item in parts:
        value = _normalize_text(item)
        if value:
            result.append(_ko.realized_action(value))
    return "\n".join(result)


def visible_claim_text(value, fallback):
    """Recover physical item boundaries before the visible hash view folds them."""
    if isinstance(value, str):
        return value
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        return "\n\n".join(value)
    return fallback


def _normalized_visible_value(field, value):
    if field in {"sub","gate","fact"}:
        if not _nonempty_text(value):
            return None
        normalized=_normalize_text(value)
        return normalized if _nonempty_text(normalized) else None
    if field=="implication":
        if not isinstance(value,list) or not value or any(not _nonempty_text(x) for x in value):
            return None
        normalized=tuple(_normalize_text(x) for x in value)
        if any(not _nonempty_text(x) for x in normalized):
            return None
        return normalized
    return None

def _visible_value_text(value):
    if value is None:
        return ""
    if isinstance(value,tuple):
        return " | ".join(value)
    return str(value)

def _strength_multiset_covers(required,evidence):
    pool=sorted(evidence)
    for target in sorted(required,reverse=True):
        candidates=[(idx,value) for idx,value in enumerate(pool) if value>=target]
        if not candidates:
            return False
        idx,_=candidates[0]
        pool.pop(idx)
    return True


@dataclass(frozen=True)
class ContractIssue:
    """One shared rule result; entrypoints only render it differently."""

    rule_id: str
    field: str
    expected: object
    actual: object
    message: str

    @property
    def disposition(self):
        """Repair routing for shared 0.6 issues, never a publication decision."""
        if self.rule_id == "C06.QUANTITY.UNSUPPORTED":
            return "PARSER_UNSUPPORTED"
        if self.rule_id in ("C06.KO.FACT_CONTRADICTION", "C06.KO.EDITORIAL_REVIEW"):
            return self.rule_id.rsplit(".", 1)[1]
        if self.rule_id.startswith("C06.GROUNDING.") and not self.rule_id.startswith("C06.GROUNDING.FIELD_REFS."):
            return "EVIDENCE_MISSING"
        return "STRUCTURAL_ERROR"

    def as_finding(self, scope: str) -> dict:
        # Preserve established CLI wording without duplicating rule decisions.
        message = {
            "C06.GROUNDING.OCCURRENCES": "dimension is not grounded in the referenced quote/claim evidence; uncovered signal occurrences remain",
            "C06.GROUNDING.MODALITY": "changed-state modality is stronger than the referenced quote/claim evidence",
        }.get(self.rule_id, self.message)
        return {
            "scope": scope, "rule_id": self.rule_id, "field": self.field, "disposition": self.disposition,
            "expected": self.expected, "actual": self.actual,
            "message": message,
        }


@dataclass(frozen=True)
class ResolvedEvidenceContext:
    """Detached JSON snapshot of evidence already resolved by a trusted caller.

    Its scope is explicit. It does not infer authority from a row's own labels.
    Accessors return detached containers, so mutation cannot change a later
    check's snapshot. JSON payloads contain no caller-owned mutable references.
    """

    scope: str
    _support_json: str
    _texts_json: str
    _packages_json: str
    _source_records_json: str = "null"

    @classmethod
    def from_maps(cls, *, scope, support, texts, packages, source_records=None):
        if scope not in {"bound_upstream", "local_row"}:
            raise ValueError("unknown content evidence context scope")
        if not all(isinstance(value, dict) for value in (support, texts, packages)):
            raise ValueError("resolved evidence context requires three explicit maps")
        if any(not isinstance(key, str) for values in (support, texts, packages) for key in values):
            raise ValueError("evidence context map keys must be strings")
        normalized_support = {}
        for ref, fields in support.items():
            if not isinstance(fields, (set, frozenset, list, tuple)) or any(
                not isinstance(field, str) or field not in VISIBLE_COPY_FIELDS
                for field in fields
            ):
                raise ValueError("evidence context contains invalid visible field support")
            normalized_support[ref] = sorted(set(fields))
        if any(not isinstance(values, list) or any(not isinstance(value, str) for value in values)
               for values in texts.values()):
            raise ValueError("evidence context requires text arrays")
        if any(not isinstance(values, list) or any(not isinstance(value, dict) for value in values)
               for values in packages.values()):
            raise ValueError("evidence context requires package arrays")
        if source_records is not None and (
            not isinstance(source_records, list) or any(
                not isinstance(record, dict)
                or set(record) != {"container", "source"}
                or record.get("container") not in {"fact_sources", "source_discovery_ledger"}
                or not isinstance(record.get("source"), dict)
                for record in source_records
            )
        ):
            raise ValueError("resolved evidence context requires source-record snapshots")
        dump = lambda value: json.dumps(value, sort_keys=True, ensure_ascii=False,
                                        separators=(",", ":"), allow_nan=False)
        normalized_records = None if source_records is None else [
            json.loads(key) for key in sorted({dump(record) for record in source_records})
        ]
        return cls(scope, dump(normalized_support), dump(texts), dump(packages), dump(normalized_records))

    def legacy_maps(self):
        """Compatibility adapter, not a second authority resolution."""
        return (
            {ref: set(fields) for ref, fields in json.loads(self._support_json).items()},
            json.loads(self._texts_json),
            json.loads(self._packages_json),
        )

    def source_records(self):
        """Detached preservation inventory, or None if this scope did not resolve it."""
        return json.loads(self._source_records_json)

    @property
    def unverified_scopes(self):
        return () if self.scope == "bound_upstream" else (
            "locked_upstream_authority", "actual_visible_copy_delta", "materialized_operation",
        )


def density_policy_issues(density, *, no_change: bool):
    """Shape + density policy only; never certifies declared evidence as true."""
    if not isinstance(no_change, bool):
        raise ValueError("density policy requires an explicit boolean mode")
    prefix = "content_enrichment_audit.density_audit"
    issues = []
    def issue(code, field, expected, actual, message):
        issues.append(ContractIssue(code, field, expected, actual, message))
    if not isinstance(density, dict) or density.get("status") != "PASS":
        issue("C06.DENSITY.STATUS", prefix + ".status", "PASS",
              density.get("status") if isinstance(density, dict) else density,
              "0.6 content_enrichment_audit.density_audit must be structured PASS")
    if not isinstance(density, dict):
        return issues
    dimensions = density.get("dimensions")
    if not isinstance(dimensions, dict) or set(dimensions) != set(DENSITY_DIMENSIONS):
        issue("C06.DENSITY.DIMENSIONS", prefix + ".dimensions", list(DENSITY_DIMENSIONS),
              dimensions, f"0.6 density_audit.dimensions must contain exactly {list(DENSITY_DIMENSIONS)}")
        return issues
    if any(not isinstance(dimensions[name], bool) for name in DENSITY_DIMENSIONS):
        issue("C06.DENSITY.BOOLEANS", prefix + ".dimensions", "exact boolean dimensions",
              dimensions, "0.6 density_audit dimensions must all be booleans")
        return issues
    supported = sum(value is True for value in dimensions.values())
    count = density.get("supported_dimension_count")
    if not isinstance(count, int) or isinstance(count, bool):
        issue("C06.DENSITY.COUNT_TYPE", prefix + ".supported_dimension_count",
              "non-boolean integer", count,
              "0.6 density_audit.supported_dimension_count must be a non-boolean integer")
    elif count != supported:
        issue("C06.DENSITY.COUNT", prefix + ".supported_dimension_count", supported, count,
              f"0.6 density_audit.supported_dimension_count={count} != {supported}")
    if not _nonempty_text(density.get("evidence_notes")):
        issue("C06.DENSITY.NOTES", prefix + ".evidence_notes", "non-empty string",
              density.get("evidence_notes"), "0.6 density_audit.evidence_notes required")
    minimum = 4 if no_change else 1
    if supported < minimum:
        issue("C06.DENSITY.MINIMUM", prefix + ".supported_dimension_count", f">= {minimum}",
              supported,
              f"zero-delta 0.6 requires at least four evidence-supported Deep Summary dimensions; found {supported}"
              if no_change else "changed 0.6 copy requires at least one evidence-supported Deep Summary dimension")
    if no_change and dimensions.get("changed_state") is not True:
        issue("C06.DENSITY.CHANGED_STATE", prefix + ".dimensions.changed_state", True,
              dimensions.get("changed_state"),
              "zero-delta 0.6 requires changed_state=true in the density audit")
    return issues



def field_evidence_ref_issues(entry):
    """Validate the opt-in field map without inventing upstream authority.

    The legacy fields x refs contract is unchanged when the key is absent.
    The map, when present, is a complete partition/overlap of the declared refs,
    not an extra pool of evidence or an inherited-fact verification exemption.
    """
    if not isinstance(entry, dict) or "field_evidence_refs" not in entry:
        return []
    path = "content_enrichment_audit.density_audit.dimension_evidence.field_evidence_refs"
    def issue(suffix, expected, actual, message):
        return [ContractIssue("C06.GROUNDING.FIELD_REFS." + suffix, path, expected, actual, message)]
    fields = entry.get("fields")
    refs = entry.get("evidence_refs")
    mapping = entry["field_evidence_refs"]
    if not isinstance(mapping, dict):
        return issue("SHAPE", "object", mapping, "field_evidence_refs must be an object")
    if (not isinstance(fields, list) or not fields
            or any(not isinstance(f, str) or f not in VISIBLE_COPY_FIELDS for f in fields)
            or len(fields) != len(set(fields)) or set(mapping) != set(fields)):
        return issue("FIELDS", "exactly the mapped governed fields", mapping,
                     "field_evidence_refs must cover exactly the mapped governed fields")
    if (not isinstance(refs, list) or not refs or any(not _nonempty_text(r) for r in refs)
            or len(refs) != len({r.strip() for r in refs})):
        return issue("REFS", "unique non-empty evidence_refs", refs,
                     "field_evidence_refs requires unique non-empty declared evidence_refs")
    used = set()
    for field, values in mapping.items():
        if (not isinstance(values, list) or not values or any(not _nonempty_text(r) for r in values)
                or len(values) != len({r.strip() for r in values})):
            return issue("REFS", "non-empty unique refs for " + field, values,
                         "each field_evidence_refs entry must contain unique non-empty refs")
        used.update(r.strip() for r in values)
    if used != {r.strip() for r in refs}:
        return issue("UNION", "union equals declared evidence_refs", sorted(used),
                     "field_evidence_refs union must equal declared evidence_refs; no hidden or unused refs")
    return []


def dimension_field_refs(entry):
    """Return normalized field -> refs after shape validation; never fallback on malformed opt-in."""
    issues = field_evidence_ref_issues(entry)
    if issues:
        raise ValueError(issues[0].message)
    if "field_evidence_refs" in entry:
        return {f: [r.strip() for r in values] for f, values in entry["field_evidence_refs"].items()}
    return {f: [r.strip() for r in entry.get("evidence_refs", [])]
            for f in entry.get("fields", [])}


def distinct_visible_fields(normalized_by_field, fields):
    """Reuse only identical *complete* normalized fields, not equal tokens/numbers.

    A tuple of implication items stays distinct from a scalar containing a pipe.
    Repeated sentences within one field and differently worded claims keep their
    occurrence counts. This is literal copy identity, not semantic entailment.
    """
    out = []
    seen = set()
    for field in fields:
        value = normalized_by_field.get(field)
        key = (type(value), value)
        if key not in seen:
            seen.add(key)
            out.append(field)
    return out


def grounding_issues(dimension: str, visible_counts: Mapping, evidence_counts: Mapping,
                     visible_strengths: Mapping[str, Sequence[int]],
                     evidence_strengths: Mapping[str, Sequence[int]], *, require_realized: bool):
    """Common occurrence/modality policy over existing extractor observations.

    Callers must explicitly choose realized-state policy. The extractor is still
    the legacy finite signal engine; absence of issues is not full semantic proof.
    """
    if dimension not in DENSITY_DIMENSIONS or not isinstance(require_realized, bool):
        raise ValueError("grounding policy requires a known dimension and boolean mode")
    field = "content_enrichment_audit.density_audit.dimension_evidence." + dimension + ".evidence_refs"
    issues = []
    missing = {
        signal: {"required_occurrences": count, "evidence_occurrences": evidence_counts.get(signal, 0)}
        for signal, count in visible_counts.items() if evidence_counts.get(signal, 0) < count
    }
    if missing:
        issues.append(ContractIssue(
            "C06.GROUNDING.OCCURRENCES", field, "evidence covering every mapped signal occurrence", missing,
            f"{'zero-delta ' if require_realized else ''}0.6 dimension {dimension} is not grounded in referenced upstream source quote/claim evidence "
            f"for every signal occurrence; missing={missing}",
        ))
    if dimension != "changed_state":
        return issues
    gaps = {key: list(required) for key, required in visible_strengths.items()
            if not _strength_multiset_covers(required, evidence_strengths.get(key, []))}
    if gaps:
        issues.append(ContractIssue(
            "C06.GROUNDING.MODALITY", field, "same subject/state at equal-or-stronger modality", gaps,
            "0.6 changed_state subject/modality claims are not grounded in referenced upstream evidence; "
            f"required_current_strengths={gaps}",
        ))
    realized = any(
        any(strength >= 2 for strength in strengths)
        and _strength_multiset_covers([strength for strength in strengths if strength >= 2],
                                     evidence_strengths.get(key, []))
        for key, strengths in visible_strengths.items()
    )
    if require_realized and not realized:
        issues.append(ContractIssue(
            "C06.GROUNDING.REALIZED", field, "at least one evidence-grounded realized state", False,
            "zero-delta 0.6 changed_state requires at least one evidence-grounded realized strength-2 subject/state claim",
        ))
    return issues


def quantity_coverage_issues(row):
    """Do not certify a compound amount that this bounded parser cannot resolve."""
    issues = []
    for field in VISIBLE_COPY_FIELDS:
        text = _visible_value_text(_normalized_visible_value(field, row.get(field)))
        unsupported = _semantic_atoms.unsupported_quantity_spans(text)
        if unsupported:
            issues.append(ContractIssue(
                "C06.QUANTITY.UNSUPPORTED", field,
                "fully parsed Korean quantity or currency amount",
                [raw for _, _, raw in unsupported],
                "PARSER_UNSUPPORTED: Korean quantity is unresolved; request parser or editorial review",
            ))
    return issues


# Additional constraints on an already referenced quote. These checks may
# reject a claim, but cannot independently authorize one or supply evidence.
_KO_SENTENCE = re.compile(r"(?<!\d)[.。!?;]|[.。!?;](?!\d)|\n")
_KO_SCOPE = re.compile(r"(?:이고|이며|지만|반면|였고)\s+|,\s+")
_KO_LIMIT = re.compile(
    r"(?<![가-힣])(?:대략(?:적으로|적)?|정도)|(?<=[원톤대%])정도|"
    r"넘지\s*않|초과하지\s*않|미만|이하|이상|초과|최대|최소|상한|하한|이내|"
    r"넘는|넘었|웃돌|밑돌|적어도|가량|수준|안팎|내외|(?<![가-힣])약" + _ko.AMOUNT_LOOKAHEAD + r"|(?<=원)대|(?<=달러)대"
)
# Korean attributive future forms end in jongseong rieul (including 을).
_KO_FUTURE_END = "[" + "".join(chr(i) for i in range(0xAC00 + 8, 0xD7A4, 28)) + "]"
_KO_PHASE = re.compile(
    _KO_FUTURE_END + r"\s*(?:것|거(?:다|예요|야)|듯|수(?:도|가|는)?\s*(?:있|없)|지도\s*모르|지도\s*모른)|겠|"
    r"지급|납부|집행(?!액)|수령|지출|상환|교부|청구|책정|배정|송금|"
    r"검토|제안|예정|예고|목표|계획|전망|예상|추정|가능|확정|승인|발표|체결|착공|준공|가동(?!률)|"
    r"출하|양산|준비|추진|예비|시행|보류|허가|완료|중단|중지|때문에|원인으로|실적|과거|현재|향후|내년|지난해|올해|누적|연간|월간|(?<![가-힣])연(?=\s*\d)|연평균|월평균|평균|"
    r"(?<=[원대톤])\s*(?:씩|당|짜리)|(?<![가-힣])각각"
)
_KO_METRIC = re.compile(
    r"회수율|재활용률|충전량|방전량|낙찰률|응찰률|조달액|집행액|가동률|이용률|"
    r"매출액|매출|영업이익|순이익|총자산|자기자본|총사업비|생산량|판매량|출하량|"
    r"생산능력|생산\s*용량|정격\s*출력|발전량|인도량|공급량"
)
_KO_ACTOR = re.compile(r"([가-힣A-Za-z0-9-]+(?:\s+[가-힣]+){0,2})\s+(?:설비|공장|발전소|사업장|저장소)(?:은|는|이|가|의)")
_KO_RATED = re.compile(
    r"(?:The rated output is |La puissance nominale est de |Die Nennleistung beträgt |"
    r"La potencia nominal es de |定格出力は)([0-9]+) MW(?:\.|です。)"
)


_KO_RATIO_ROW = re.compile(
    r"(?P<label>[가-힣A-Za-z]{2,20} [12][0-9]{3}년(?: [1-4]분기)? "
    r"(?:자기자본|총사업비|총자산|매출액|발전량) 대비)\s*\(%\)\s*(?P<n>[0-9]+(?:\.[0-9]+)?)"
)


# Lexical equivalence is separate from predicate, role and quantity parsing.
# Unknown translations require review. A matching number alone is insufficient.
_CONCEPTS = {
    "utilization": ("utilization rate", "capacity utilization", "capacity utilization rate", "가동률", "이용률"),
    "recovery rate": ("회수율",), "recycling rate": ("재활용률",),
    "revenue": ("매출", "매출액"), "profit": ("이익",), "operating profit": ("영업이익",),
    "board": ("board of directors", "이사회"), "company": ("회사",),
    "plan": ("계획",), "investment": ("투자", "투자액"), "budget": ("예산",),
    "contract": ("계약",), "acquisition": ("인수",),
}
_CONCEPT = {word: key for key, aliases in _CONCEPTS.items() for word in (key, *aliases)}
_SCALE = {"": 0, "k": 3, "m": 6, "bn": 9, "tn": 12}


def _assertion_key(text, korean):
    """Return only fully consumed, affirmative, realized assertions."""
    text = " ".join(text.split()).removesuffix(".").casefold()
    action = re.fullmatch(
        r"([가-힣]+)[가는]\s+([가-힣]+)[을를]\s+승인(?:했|하였)다" if korean else
        r"(?:the )?([a-z ]+?) (?:has )?approved (?:the )?([a-z ]+)", text)
    if action:
        actor, obj = (_CONCEPT.get(word) for word in action.groups())
        return ("approve", actor, obj) if actor and obj else None
    observations = _semantic_atoms.quantitative_observations(text)
    if len(observations) != 1:
        return None
    q = observations[0]
    if q.bound or q.sign or q.denominator or q.magnitude not in _SCALE:
        return None
    before, after = text[:q.start].strip(), text[q.end:].strip()
    if korean:
        label = re.fullmatch(r"([가-힣]+?)(?:[은는이가]|[:：])?", before)
        if after not in ("", "였다", "이다", "이었다", "입니다"):
            return None
    else:
        label = re.fullmatch(r"(?:the )?([a-z ]+?) (?:is|was|reached|stood at|stands at|:)", before)
        if after:
            return None
    concept = _CONCEPT.get(label[1]) if label else None
    if not concept:
        return None
    # Decimal string exponent avoids rounding even for long integers.
    value = Decimal(q.number + "e" + str(_SCALE[q.magnitude]))
    return ("quantity", concept, q.currency_code, q.currency_symbol, q.unit, value)


def comparison_quote(text):
    """Project only independently formatted rows and rated output."""
    ratio = _KO_RATIO_ROW.fullmatch(text)
    if ratio:
        return ratio["label"] + " " + ratio["n"] + "%이다."
    prefix, _, sentence = text.rpartition(". ")
    m = _KO_RATED.fullmatch(sentence)
    if not m:
        return text
    return (prefix + ". " if prefix else "") + "정격 출력은 " + m[1] + " MW이다."


def translated_target(target, projected):
    if projected == target:
        return True
    if not target or not re.search("[가-힣]", target):
        return False
    if re.search("[가-힣]", projected):
        return _ko.metric_name(target) == _ko.metric_name(projected)
    source = _assertion_key(projected, False)
    return source is not None and source == _assertion_key(target, True)


def comparison_values(target, values):
    """Render once per quote, only for the consuming field's exact text."""
    key = None
    if target and re.search("[가-힣]", target):
        key = _ko.comparison_key(target, _semantic_atoms.quantitative_observations(target))
    for value in values:
        if key and key == _ko.comparison_key(value, _semantic_atoms.quantitative_observations(value)):
            yield target
        else:
            yield target if translated_target(target, comparison_quote(value)) else value


_KO_JOIN = re.compile(r"\s+(?:및|그리고)\s+")


def _metric_clauses(clause):
    # Do not split lists such as '매출액 및 영업이익은 ...' or strip a
    # shared qualifier. Require a separately labeled value on both sides.
    # Whitespace folding can join complete facility statements from adjacent
    # bullets. Require an explicit subject and value in each statement.
    facilities = re.split(r"(?<=이다)\s+", clause.strip())
    separate = len(facilities) > 1 and all(
        _KO_ACTOR.match(part) and part.endswith("이다")
        and _semantic_atoms.quantitative_observations(part)
        for part in facilities
    )
    parts = facilities if separate else _KO_JOIN.split(clause)
    if len(parts) < 2:
        return (clause,)
    if any(_ko.polarity(part) or _ko.RECURRENCE.search(part)
           or _KO_DATE.search(part) or _KO_PHASE.search(part) for part in parts):
        return (clause,)
    if separate:
        return parts
    if all(_KO_ACTOR.match(part.strip()) and not _KO_LIMIT.search(part)
           and len(_semantic_atoms.quantitative_observations(part)) == 1
           for part in parts):
        return parts
    # Only split independent topics. Bind each limit within its own part,
    # never move a shared limit or condition to another observation.
    if not _ko.condition(clause) and all(_KO_LIMIT.search(part) for part in parts):
        groups = [_binding.facts(part) for part in parts]
        if (all(len(g) == 1 and g[0].label for g in groups)
                and len({g[0].label for g in groups}) == len(parts)):
            return parts
    first = _KO_METRIC.search(parts[0])
    if not first or parts[0][:first.start()].strip():
        return (clause,)
    if all(
        _KO_METRIC.search(part) and _semantic_atoms.quantitative_observations(part)
        for part in parts
    ):
        return parts
    return (clause,)


_KO_INTRO = re.compile(r"^(?:또한|한편|아울러|그리고)\s+")
_KO_CHOICE = re.compile(r"(?<![가-힣])(?:또는|혹은|아니면)(?![가-힣])")


def _ko_signature(clause):
    def terms(pattern):
        return tuple(re.sub(r"\s+", "", m[0]) for m in pattern.finditer(clause))
    limits = terms(_KO_LIMIT)
    negative = _ko.polarity(clause)
    phase = terms(_KO_PHASE) + terms(_ko.RECURRENCE)
    # Exclude only standalone introductory words, not facility name prefixes.
    actor_text = _KO_INTRO.sub("", clause.lstrip(), count=1)
    actors = tuple(m[1] for part in _KO_JOIN.split(actor_text) for m in _KO_ACTOR.finditer(part))
    periods = tuple(_period_key(date) for date in _KO_DATE.finditer(clause))
    return limits, negative, phase, tuple(map(_ko.metric_name, terms(_KO_METRIC))), actors, periods


def _ko_range_roles(clause, quantities):
    """Keep each alternative or interval endpoint attached to its peers."""
    roles = _ko.symbolic_roles(clause, quantities)
    _ko.bind_parts(clause, quantities, roles)
    destinations = set()
    for i, q in enumerate(quantities):
        factor = _ko.basis_identity(clause, quantities, i)
        if factor:
            roles[i].append(("basis", factor))
    # Do not let a shorter list or one surviving parsed amount stand for
    # the entire choice. Keep independent sentences outside this scope.
    choices = tuple(_KO_CHOICE.finditer(clause))
    if choices:
        values = tuple(q.signal for q in quantities)
        links = tuple((m[0], sum(q.end <= m.start() for q in quantities)) for m in choices)
        positions = [0, *(pos for _, pos in links), len(values)]
        if any(a == b for a, b in zip(positions, positions[1:])):
            # A missing option must not be interchangeable with another
            # unparsed option. Keep the full wording for ambiguous syntax.
            values = (clause,)
        for i, role in enumerate(roles):
            role.append(("alternative", i, values, links))
    for i, (left, right) in enumerate(zip(quantities, quantities[1:])):
        link = clause[left.end:right.start].strip()
        suffix = clause[right.end:].lstrip()
        if link == "에서" and _ko.completed_change(left, right, suffix):
            roles[i].append(("previous", right.signal))
            destinations.add(i + 1)
            continue
        between = suffix.startswith("사이")
        if link in ("과", "와") and between:
            link = "사이"
        elif link not in ("에서", "부터", "내지"):
            continue
        end = "사이" if between else "까지" if suffix.startswith("까지") else ""
        interval = (left.signal, link, right.signal, end)
        roles[i].append(("start", interval))
        roles[i + 1].append(("end", interval))
    # One endpoint can be suppressed by the unsupported-quantity parser.
    # Keep the surviving endpoint qualified even in that case.
    for i, q in enumerate(quantities):
        if roles[i] or i in destinations:
            continue
        if (re.search(r"\d[\d,.\s십백천만억조]*(?:원|달러|엔|톤|대|MW|%|t)?\s*(?:내지|에서|부터)\s*$",
                      clause[:q.start])
                or re.match(r"\s*(?:내지|에서|부터)\s*\d", clause[q.end:])):
            roles[i].append(("unresolved", clause))
    return roles


def _correction_clauses(sentence):
    """Project only a direct same-basis correction with a plain affirmative tail."""
    if not re.search(r"아니라|아닌", sentence):
        return None
    values = _semantic_atoms.quantitative_observations(sentence, include_temporal=True)
    if len(values) != 2:
        return None
    old, new = values
    if (old.identity[3:] != new.identity[3:] or old.bound or new.bound
            or old.signal == new.signal or _KO_LIMIT.search(sentence)
            or _KO_PHASE.search(sentence) or _ko.polarity(sentence[:old.start])):
        return None
    if not re.fullmatch(r"\s*[이가]?\s*(?:아니라|아닌)\s*,?\s*", sentence[old.end:new.start]):
        return None
    if not re.fullmatch(r"\s*(?:이다|다|입니다)\s*", sentence[new.end:]):
        return None
    prefix = sentence[:old.start].rstrip()
    return (sentence[:old.end] + "이 아니다", prefix + " " + sentence[new.start:].lstrip())


def _ko_clauses(sentence):
    # A presentation comma directly after a partitive does not begin
    # a new independent claim.
    sentence = re.sub(r"((?:\d|원|달러|엔|톤|대|MW|MWh|%)\s*(?:중|가운데)(?:에서|에)?),\s+",
                      r"\1 ", sentence)
    # Keep independent subjects separate even without a numeric object.
    if ", " in sentence:
        parts = re.split(r",\s+", sentence)
        positions = [i for i, part in enumerate(parts)
                     if (_binding.has_topic(part) and not _qualifies_previous(part.strip(), parts[i-1] if i else ""))
                     or _semantic_atoms.quantitative_observations(
                         re.sub(r"\d+월(?=\s|$)", "", part))]
        if positions:
            starts = [0, *positions[1:]]
            sentence = ", ".join(" ".join(parts[a:b]) for a, b in
                                 zip(starts, starts[1:] + [len(parts)]))
    if _KO_CHOICE.search(sentence) or _ko.condition(sentence):
        # A comma can introduce the final option of a longer list.
        yield sentence
    elif correction := _correction_clauses(sentence):
        yield from correction
    else:
        scopes = []
        for scope in _KO_SCOPE.split(sentence):
            # A coordinating ending before a bare approval requirement
            # must not leave the preceding value unconditional.
            if scopes and re.search(r"\d", scopes[-1]) and _qualifies_previous(scope.strip(), scopes[-1]):
                scopes[-1] += " " + scope
            else:
                scopes.append(scope)
        for scope in scopes:
            yield from _metric_clauses(scope)


def _period_contexts(sentence):
    facts = bind_period_facts(sentence)
    if not facts:
        return ()
    if not (_ko.condition(sentence) or _KO_LIMIT.search(sentence) or _ko.polarity(sentence)):
        # Emit each intact pair exactly once. Single sentences and lists now
        # consume the same observations, independent of the other side.
        result = []
        for fact in facts:
            pair = fact.subject_metric + " " + sentence[fact.period_span[0]:fact.value.end]
            result.extend(_ko_contexts(pair))
        return tuple(result)
    signature = _ko_signature(sentence)
    quantities = tuple(q for fact in facts for q, _ in fact.observations())
    roles = _ko_range_roles(sentence, quantities)
    operators = _ko.operators(sentence, quantities)
    limits, negative, phases, metrics, actors, periods = signature
    # Relative dates also appear in phase markers. Their order follows the pairs.
    shared = (limits, negative, tuple(sorted(phases)), metrics, actors, tuple(sorted(periods)))
    observations = (pair for fact in facts for pair in fact.observations())
    return tuple((q.signal, shared + (key, tuple(role), op))
                 for (q, key), role, op in zip(observations, roles, operators, strict=True))


_PENDING = re.compile(r"보류|대기|미정|검토|예정|미확정|미결|유보|중단|연기|[해돼아어]야\s*(?:한|합|하|된|되)")
_TRANSACTION_ROLE = re.compile(
    r"(?:회사|이사회|위원회|정부|당국|주주|발주처|경영진|기관|계약|체결|집행|자금|지급|"
    r"조달|확보|납입|승인|허가|의결|결재|동의|인가|확정|절차|시기|일정)$"
)
_APPROVAL = re.compile(r"(?:승인|허가|동의|인가|의결|결재)(?:이|가|을|를)?\s*(?:필요|요구|전제|조건|대기|미정|있어야|받아야)")


# A subjectless qualification can be separated by a full stop or a
# newline. Do not transfer that qualification across quote boundaries,
# independent subjects, or a second numerical statement.
def _qualifies_previous(part, previous):
    # Explicit references may contain dates, but a new labeled amount
    # owns its own conditions, even if its topic is also a tax term.
    topic = re.sub(r"^(?:단|다만|참고로)[,，]\s*", "", part)
    if (_binding.has_topic(topic) and not re.match(r"(?:이|위|해당|앞선|상기)\s*(?:금액|수치|값|규모)", topic)
            and any(q.currency_code or q.currency_symbol or q.unit
                    for q in _semantic_atoms.quantitative_observations(topic))):
        return False
    # An explicit reference binds even when the predicate is new. Preserve
    # the whole wording, without guessing whether it is a final approval.
    if re.match(r"^(?:(?:단|다만)[,，]?\s*)?(?:(?:이|위|해당|앞선|상기)\s*"
                r"(?:금액|수치|값|규모|금액대)[은는이가]|이는|이것은|"
                r"(?:부가(?:가치)?세|세금|VAT|금액|수치|한도|조건|기준|전제)[은는이가])\s+", part):
        return True
    if _APPROVAL.search(part) or _ko.polarity(part) or _ko.condition(part) or _PENDING.search(part):
        # An actor or a step in the transaction can qualify the preceding
        # value. An independent topical noun owns its own restriction.
        # A nominative before a separate predicate is an owner, but
        # words inside the approval phrase ("추가 승인", "허가") are not.
        approval = _APPROVAL.search(topic)
        prefix = topic[:approval.start()] if approval else topic
        owner = re.match(r"^(.+?)[은는]\s+", prefix)
        if not owner:
            owner = re.match(r"^(.{2,}?)[이가]\s+", prefix)
        if not owner:
            return True
        name = owner[1]
        if re.match(r"^(?:별도|다른|별개|타)\s", name):
            return False
        # In an active requirement the topic is the decision maker,
        # unlike a project that itself requires another party's approval.
        predicate = topic[owner.end():]
        if re.match(r"(?:아직\s+)?(?:승인|의결|결재|동의|허가)(?:해야|하여야|하지\s+않)", predicate):
            return True
        return bool(name in previous or re.match(r"^(?:해당|그|이|위|상기)\s", name)
                    or _TRANSACTION_ROLE.search(name))
    if _ko.FOLLOWUP.fullmatch(re.sub(r"이며\s*변경될\s*수\s*있다$", "", part)):
        return True
    # Preserve new caveat wording as opaque text, without interpreting it.
    # Explicit subjects or new figures require independent segmentation.
    return (re.match(r"^(?:단|다만)[,，]\s*", part)
            and not re.search(r"\d|[가-힣]+[은는이가]\s+", part))


def _claim_sentences(text):
    pending = None
    for part in _KO_SENTENCE.split(text):
        if not part.strip():
            continue
        if pending is not None:
            if re.search(r"\d", pending) and _qualifies_previous(part.strip(), pending):
                extended = re.fullmatch(r"(.+?)이며\s*변경될\s*수\s*있다", part.strip())
                note = _ko.FOLLOWUP.fullmatch(extended[1] if extended else part.strip())
                if note:
                    pending = re.sub(r"(?:이다|입니다)$", "", pending.rstrip())
                    pending += "(" + note["note"] + ")"
                    if extended:
                        pending += "(변경될 수 있다)"
                else:
                    pending += " " + part.strip()
                continue
            yield pending
        pending = part
    if pending is not None:
        yield pending


def _claim_segments(text, symbols_only):
    for sentence in _claim_sentences(text):
        bound = () if symbols_only else _period_contexts(sentence)
        if bound:
            yield None, bound
        else:
            for clause in _ko_clauses(sentence):
                yield clause, ()


def _ko_contexts(text, *, symbols_only=False):
    # Use the same paired presentation markup as visible copy, preserving
    # literal operators, leading signs and bounds in the original quote.
    text = _claim_text(text)
    for clause, bound in _claim_segments(text, symbols_only):
        if bound:
            yield from bound
            continue
        if not clause.strip():
            continue
        quantities = _semantic_atoms.quantitative_observations(clause, include_temporal=True)
        if symbols_only:
            for q, links in zip(quantities, _ko.symbolic_roles(clause, quantities)):
                yield q.signal, ((), (), tuple(links))
            continue
        clause = _ko.canonical_comparison(clause, quantities)
        signature = _ko_signature(clause)
        if not quantities:
            guard = _ko.condition(clause)
            yield None, signature + ((guard, clause.strip()) if guard else None,)
        roles = _ko_range_roles(clause, quantities)
        # A shared list of periods cannot distinguish swapped amounts.
        # Keep the complete observation order when any context axis repeats,
        # including nonnumeric period labels such as 지난해 and 올해.
        limits, _, _, metrics, actors, periods = signature
        ordered = any(len(axis) > 1 for axis in (limits, metrics, actors, periods))
        for index, (q, operators) in enumerate(zip(quantities, _ko.operators(clause, quantities))):
            yield q.signal, signature + (index if ordered else None, tuple(roles[index]), operators)


def _sentence_facts(text):
    for sentence in _claim_sentences(_claim_text(text)):
        if not sentence.strip():
            continue
        if "각각" in sentence or bind_period_facts(sentence):
            yield _binding.facts(sentence)
        else:
            # Keep sibling labels visible even after independent clause splitting.
            yield tuple(fact for clause in _ko_clauses(sentence)
                        for fact in _binding.facts(clause))


def shared_occurrence_issues(requests):
    """Allocate each original quote occurrence once across distinct fields."""
    bound = []
    for field, target, evidence in requests:
        if not any(re.search("[가-힣]", value) for value in (target, *(q for _, q in evidence))):
            continue
        bound.append((field, _sentence_facts(target),
                      [(slot, _sentence_facts(quote)) for slot, quote in evidence]))
    conflict = _binding.allocation_conflict(bound)
    if not conflict:
        return []
    field, fact, _ = conflict
    return [ContractIssue(
        "C06.GROUNDING.FIELD_IDENTITY", field, "distinct authorized fact occurrence",
        {"signal": fact.signal, "context": fact.context()},
        f"0.6 field {field} lacks a distinct matching evidence occurrence",
    )]


def korean_claim_issues(field, text, quotes, dimension):
    if not quotes:
        return []
    quotes = list(comparison_values(text, quotes))
    # A unit-only claim can still be constrained by Korean source prose.
    # Compare both sides in the same mode, including mixed-language refs.
    symbols_only = not any(re.search("[가-힣]", value) for value in (text, *quotes))
    if symbols_only and dimension != "quantitative_anchor":
        return []
    if not symbols_only and dimension == "quantitative_anchor":
        conflict = _binding.mismatch(_sentence_facts(text), (
            group for quote in quotes for group in _sentence_facts(quote)))
        if conflict:
            fact, candidates = conflict
            rule = "C06.KO." + _binding.mismatch_category(fact, candidates)
            return [ContractIssue(
                rule, field, "matching individual fact attribution",
                {"signal": fact.signal, "span": (fact.start, fact.end),
                 "claim": fact.context(), "source": candidates},
                f"{rule}: {field} incompatible fact attribution ({fact.signal})",
            )]
    evidence = {}
    for quote in quotes:
        for signal, signature in _ko_contexts(quote, symbols_only=symbols_only):
            evidence.setdefault(signal, []).append(signature)
    for signal, signature in _ko_contexts(text, symbols_only=symbols_only):
        if signal is None:
            if dimension != "changed_state" or not (signature[1] or signature[2]):
                continue
        elif dimension != "quantitative_anchor":
            continue
        candidates = evidence.get(signal, ())
        if not candidates:
            # Existing occurrence and modality contracts own missing evidence.
            continue
        if signature in candidates:
            candidates.remove(signature)
            continue
        # Do not infer a contradiction from lack of lexical equivalence.
        # A mismatch requires explicit review, including ambiguous scope.
        category = "EDITORIAL_REVIEW"
        if all(bool(c[1]) != bool(signature[1]) and c[:1] == signature[:1]
               and c[2:] == signature[2:] for c in candidates):
            category = "FACT_CONTRADICTION"
        return [ContractIssue(
            "C06.KO." + category, field,
            "matching bound, polarity, stage, metric, subject and period within a cited clause",
            {"signal": signal, "claim": signature, "source": candidates},
            f"C06.KO.{category}: {field} Korean claim context differs from cited evidence ({signal})",
        )]
    return []
