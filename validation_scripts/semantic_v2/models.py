"""Immutable, versioned semantic intermediate representation.

The IR records observations and provenance. It does not infer authority, promote
claims, or silently repair ambiguous source text.
"""
from __future__ import annotations

from dataclasses import dataclass, fields, is_dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from enum import Enum
import re
from typing import Any


_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_DECIMAL_RE = re.compile(r"^-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?$")


@dataclass(frozen=True, slots=True)
class IRVersion:
    schema_version: str
    extractor_version: str
    rule_version: str

    def __post_init__(self) -> None:
        _require_nonempty(self.schema_version, "schema_version")
        _require_nonempty(self.extractor_version, "extractor_version")
        _require_nonempty(self.rule_version, "rule_version")


class TermStatus(str, Enum):
    KNOWN = "KNOWN"
    ABSENT = "ABSENT"
    AMBIGUOUS = "AMBIGUOUS"
    UNPARSED = "UNPARSED"


class Decision(str, Enum):
    INVALID_STRUCTURE = "INVALID_STRUCTURE"
    SUPPORTED = "SUPPORTED"
    CONTRADICTION = "CONTRADICTION"
    UNSUPPORTED = "UNSUPPORTED"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"


class ExpressionKind(str, Enum):
    SCALAR = "SCALAR"
    ADD = "ADD"
    SUBTRACT = "SUBTRACT"
    MULTIPLY = "MULTIPLY"
    DIVIDE = "DIVIDE"
    RANGE = "RANGE"
    COMPARISON = "COMPARISON"
    APPROXIMATION = "APPROXIMATION"
    UNCERTAINTY = "UNCERTAINTY"
    RECURRENCE = "RECURRENCE"
    PARTITIVE = "PARTITIVE"
    PERCENT_OF = "PERCENT_OF"
    ADJUSTMENT = "ADJUSTMENT"
    UNPARSED = "UNPARSED"


class RelationType(str, Enum):
    CONDITION = "CONDITION"
    PREREQUISITE = "PREREQUISITE"
    CAVEAT = "CAVEAT"
    CORRECTION = "CORRECTION"
    DENIAL = "DENIAL"
    ATTRIBUTION = "ATTRIBUTION"
    ADJUSTMENT = "ADJUSTMENT"
    OTHER = "OTHER"



class ScopeNodeKind(str, Enum):
    FACT = "FACT"
    MODIFIER = "MODIFIER"


class ModifierKind(str, Enum):
    NEGATION = "NEGATION"
    CONDITION = "CONDITION"
    PREREQUISITE = "PREREQUISITE"
    APPROVAL = "APPROVAL"
    PENDING = "PENDING"
    RECURRENCE = "RECURRENCE"
    BOUND = "BOUND"
    UNCERTAINTY = "UNCERTAINTY"
    APPROXIMATION = "APPROXIMATION"
    ATTRIBUTION = "ATTRIBUTION"
    TAX_BASIS = "TAX_BASIS"
    TAX_AMOUNT = "TAX_AMOUNT"
    CHANGEABILITY = "CHANGEABILITY"
    EXCLUSION = "EXCLUSION"
    INCLUSION = "INCLUSION"
    CORRECTION = "CORRECTION"
    OTHER = "OTHER"


class ScopeResolution(str, Enum):
    RESOLVED = "RESOLVED"
    UNRESOLVED = "UNRESOLVED"


class ScopeEdgeType(str, Enum):
    APPLIES_TO = "APPLIES_TO"
    INDEPENDENT_OF = "INDEPENDENT_OF"
    NESTED_IN = "NESTED_IN"


def _require_nonempty(value: str, name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")


DEFAULT_FACT_IR_VERSION = IRVersion(
    schema_version="fact-ir-v1",
    extractor_version="fact-extractor-v1",
    rule_version="fact-rules-v1",
)


DEFAULT_SCOPE_GRAPH_IR_VERSION = IRVersion(
    schema_version="fact-ir-v1",
    extractor_version="scope-extractor-v1",
    rule_version="scope-rules-v1",
)


def _validate_spans(spans: tuple["SourceSpan", ...], name: str = "spans") -> None:
    if not isinstance(spans, tuple):
        raise TypeError(f"{name} must be a tuple")
    if any(not isinstance(span, SourceSpan) for span in spans):
        raise TypeError(f"{name} must contain SourceSpan values")


@dataclass(frozen=True, slots=True)
class SourceSpan:
    """Half-open Unicode-code-point range into one immutable source version.

    quote_id is optional during parsing. It becomes mandatory only when an
    upstream evidence-authority record binds this location to an authorized
    quote. A parser-generated span is never an authorization token.
    """

    source_id: str
    version_id: str
    source_sha256: str
    start: int
    end: int
    language: str
    block_id: str
    quote_id: str | None = None
    cell_id: str | None = None

    def __post_init__(self) -> None:
        for name in ("source_id", "version_id", "language", "block_id"):
            _require_nonempty(getattr(self, name), name)
        if not _SHA256_RE.fullmatch(self.source_sha256):
            raise ValueError("source_sha256 must be a lowercase SHA-256 hex digest")
        if isinstance(self.start, bool) or isinstance(self.end, bool):
            raise TypeError("span offsets must be integers, not booleans")
        if not isinstance(self.start, int) or not isinstance(self.end, int):
            raise TypeError("span offsets must be integers")
        if self.start < 0 or self.end <= self.start:
            raise ValueError("SourceSpan requires 0 <= start < end")
        if self.quote_id is not None:
            _require_nonempty(self.quote_id, "quote_id")
        if self.cell_id is not None:
            _require_nonempty(self.cell_id, "cell_id")

    def validate_against(self, source_text: str) -> None:
        if self.end > len(source_text):
            raise ValueError("SourceSpan exceeds decoded source length")


@dataclass(frozen=True, slots=True)
class FieldRef:
    card_id: str
    stage: str
    field_path: str
    allowed_quote_ids: tuple[str, ...]
    authority_version: str
    allowed_quote_spans: tuple[SourceSpan, ...] = ()

    def __post_init__(self) -> None:
        for name in ("card_id", "stage", "field_path", "authority_version"):
            _require_nonempty(getattr(self, name), name)
        if not isinstance(self.allowed_quote_ids, tuple):
            raise TypeError("allowed_quote_ids must be a tuple")
        if any(not isinstance(item, str) or not item.strip() for item in self.allowed_quote_ids):
            raise ValueError("allowed_quote_ids must contain non-empty strings")
        if len(self.allowed_quote_ids) != len(set(self.allowed_quote_ids)):
            raise ValueError("allowed_quote_ids must not contain duplicates")
        _validate_spans(self.allowed_quote_spans, "allowed_quote_spans")
        if any(span.quote_id not in self.allowed_quote_ids for span in self.allowed_quote_spans):
            raise ValueError("allowed_quote_spans must use an authorized quote ID")
        if len({
            (span.source_id, span.version_id, span.source_sha256, span.start, span.end, span.quote_id)
            for span in self.allowed_quote_spans
        }) != len(self.allowed_quote_spans):
            raise ValueError("allowed_quote_spans must not contain duplicates")


@dataclass(frozen=True, slots=True)
class Term:
    kind: str
    status: TermStatus
    raw: str
    canonical_id: str | None = None
    spans: tuple[SourceSpan, ...] = ()

    def __post_init__(self) -> None:
        _require_nonempty(self.kind, "kind")
        if not isinstance(self.status, TermStatus):
            raise TypeError("status must be TermStatus")
        if not isinstance(self.raw, str):
            raise TypeError("raw must be a string")
        _validate_spans(self.spans)
        if self.status is TermStatus.KNOWN:
            _require_nonempty(self.canonical_id or "", "canonical_id")
        elif self.canonical_id is not None:
            raise ValueError("only KNOWN terms may carry canonical_id")


@dataclass(frozen=True, slots=True)
class Period:
    calendar: str
    fiscal_year_start: str | None
    start: str | None
    end_exclusive: str | None
    granularity: str
    role: str
    spans: tuple[SourceSpan, ...] = ()

    def __post_init__(self) -> None:
        for name in ("calendar", "granularity", "role"):
            _require_nonempty(getattr(self, name), name)
        _validate_spans(self.spans)
        if (self.start is None) != (self.end_exclusive is None):
            raise ValueError("start and end_exclusive must both be present or both be absent")
        if self.start is not None:
            start = date.fromisoformat(self.start)
            end = date.fromisoformat(self.end_exclusive or "")
            if start >= end:
                raise ValueError("period end_exclusive must be later than start")
        if self.fiscal_year_start is not None:
            if not re.fullmatch(r"(?:0[1-9]|1[0-2])-(?:0[1-9]|[12][0-9]|3[01])", self.fiscal_year_start):
                raise ValueError("fiscal_year_start must use MM-DD")
            date.fromisoformat("2000-" + self.fiscal_year_start)


@dataclass(frozen=True, slots=True)
class Quantity:
    decimal_string: str
    unit: str | None
    currency: str | None
    scale: str | None
    dimension: str | None
    spans: tuple[SourceSpan, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.decimal_string, str) or not _DECIMAL_RE.fullmatch(self.decimal_string):
            raise ValueError("decimal_string must be an exact non-exponent decimal string")
        try:
            value = Decimal(self.decimal_string)
        except InvalidOperation as exc:
            raise ValueError("decimal_string is not a valid Decimal") from exc
        if not value.is_finite():
            raise ValueError("quantity must be finite")
        _validate_spans(self.spans)
        for name in ("unit", "currency", "scale", "dimension"):
            value = getattr(self, name)
            if value is not None and (not isinstance(value, str) or not value.strip()):
                raise ValueError(f"{name} must be None or a non-empty string")


@dataclass(frozen=True, slots=True)
class Expression:
    kind: ExpressionKind
    children: tuple[Expression | Quantity, ...] = ()
    operand_order: tuple[int, ...] = ()
    comparator: str | None = None
    bounds: tuple[str | None, str | None] | None = None
    inclusive: bool | None = None
    uncertainty: str | None = None
    frequency: str | None = None
    basis: str | None = None
    spans: tuple[SourceSpan, ...] = ()
    unresolved: tuple[str, ...] = ()
    operator: str | None = None
    operator_spans: tuple[SourceSpan, ...] = ()
    sign_convention: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.kind, ExpressionKind):
            raise TypeError("kind must be ExpressionKind")
        if not isinstance(self.children, tuple) or any(
            not isinstance(child, (Expression, Quantity)) for child in self.children
        ):
            raise TypeError("children must be a tuple of Expression or Quantity")
        if not isinstance(self.operand_order, tuple):
            raise TypeError("operand_order must be a tuple")
        if self.operand_order and sorted(self.operand_order) != list(range(len(self.children))):
            raise ValueError("operand_order must be a permutation of child indices")
        if self.bounds is not None and (not isinstance(self.bounds, tuple) or len(self.bounds) != 2):
            raise ValueError("bounds must be a two-item tuple")
        _validate_spans(self.spans)
        _validate_spans(self.operator_spans, "operator_spans")
        if self.operator is not None:
            _require_nonempty(self.operator, "operator")
        if self.operator_spans and self.operator is None:
            raise ValueError("operator_spans require an operator")
        for operator_span in self.operator_spans:
            if self.spans and not any(
                parent.source_id == operator_span.source_id
                and parent.version_id == operator_span.version_id
                and parent.source_sha256 == operator_span.source_sha256
                and parent.start <= operator_span.start < operator_span.end <= parent.end
                for parent in self.spans
            ):
                raise ValueError("operator span must be contained by an expression span")
        for child in self.children:
            for child_span in child.spans:
                if self.spans and not any(
                    parent.source_id == child_span.source_id
                    and parent.version_id == child_span.version_id
                    and parent.source_sha256 == child_span.source_sha256
                    and parent.start <= child_span.start < child_span.end <= parent.end
                    for parent in self.spans
                ):
                    raise ValueError("child span must be contained by its parent expression")
        if self.sign_convention is not None and self.sign_convention not in {"unary_positive", "unary_negative", "accounting_negative", "grouping_parentheses"}:
            raise ValueError("invalid sign_convention")
        if not isinstance(self.unresolved, tuple) or any(not isinstance(x, str) or not x.strip() for x in self.unresolved):
            raise ValueError("unresolved must contain non-empty strings")
        if self.kind is ExpressionKind.UNPARSED and not self.unresolved:
            raise ValueError("UNPARSED expressions must preserve an unresolved reason or token")
        if self.kind is ExpressionKind.SCALAR:
            if len(self.children) != 1 or not isinstance(self.children[0], Quantity):
                raise ValueError("SCALAR requires exactly one Quantity child")
        if self.kind in {
            ExpressionKind.ADD, ExpressionKind.SUBTRACT, ExpressionKind.MULTIPLY,
            ExpressionKind.DIVIDE, ExpressionKind.RANGE, ExpressionKind.PARTITIVE,
        }:
            if len(self.children) != 2:
                raise ValueError(f"{self.kind.value} requires exactly two ordered operands")
            if self.operand_order not in {(0, 1), (1, 0)}:
                raise ValueError(f"{self.kind.value} requires an explicit operand_order")
        if self.kind is ExpressionKind.PERCENT_OF:
            # One operand represents an explicitly unresolved omitted base.
            # A complete expression requires base then ratio, in source order.
            if len(self.children) == 1 and self.unresolved:
                if self.operand_order not in {(), (0,)}:
                    raise ValueError("partial PERCENT_OF requires one ratio operand")
            elif len(self.children) != 2 or self.operand_order != (0, 1):
                raise ValueError("PERCENT_OF requires two ordered operands or one explicitly unresolved operand")
        if self.kind is ExpressionKind.UNCERTAINTY and len(self.children) != 2:
            raise ValueError("UNCERTAINTY requires exactly two ordered children")
        if self.kind in {ExpressionKind.APPROXIMATION, ExpressionKind.RECURRENCE, ExpressionKind.COMPARISON} and len(self.children) != 1:
            raise ValueError(f"{self.kind.value} requires exactly one child")
        if self.kind is ExpressionKind.ADJUSTMENT and len(self.children) not in {1, 2}:
            raise ValueError("ADJUSTMENT requires one or two ordered children")
        for name in ("comparator", "uncertainty", "frequency", "basis"):
            value = getattr(self, name)
            if value is not None and (not isinstance(value, str) or not value.strip()):
                raise ValueError(f"{name} must be None or a non-empty string")


@dataclass(frozen=True, slots=True)
class Transition:
    before: Quantity | Expression
    after: Quantity | Expression
    delta: Quantity | Expression | None
    direction: str
    spans: tuple[SourceSpan, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.before, (Quantity, Expression)) or not isinstance(self.after, (Quantity, Expression)):
            raise TypeError("transition endpoints must be Quantity or Expression")
        if self.delta is not None and not isinstance(self.delta, (Quantity, Expression)):
            raise TypeError("delta must be Quantity, Expression, or None")
        if self.direction not in {"increase", "decrease", "unchanged", "unknown"}:
            raise ValueError("invalid transition direction")
        _validate_spans(self.spans)


@dataclass(frozen=True, slots=True)
class Event:
    event_id: str
    actor: Term | None
    action: Term
    state: str
    completion: str
    polarity: str
    periods: tuple[Period, ...] = ()
    transition: Transition | None = None
    spans: tuple[SourceSpan, ...] = ()

    def __post_init__(self) -> None:
        _require_nonempty(self.event_id, "event_id")
        if self.actor is not None and not isinstance(self.actor, Term):
            raise TypeError("actor must be Term or None")
        if not isinstance(self.action, Term):
            raise TypeError("action must be Term")
        if self.state not in {"proposed", "planned", "approved", "contracted", "executing", "completed", "cancelled", "unknown"}:
            raise ValueError("invalid event state")
        if self.completion not in {"complete", "partial", "pending", "unknown"}:
            raise ValueError("invalid event completion")
        if self.polarity not in {"affirmative", "negative", "unknown"}:
            raise ValueError("invalid event polarity")
        if not isinstance(self.periods, tuple) or any(not isinstance(x, Period) for x in self.periods):
            raise TypeError("periods must be a tuple of Period")
        if self.transition is not None and not isinstance(self.transition, Transition):
            raise TypeError("transition must be Transition or None")
        _validate_spans(self.spans)


@dataclass(frozen=True, slots=True)
class Relation:
    relation_type: RelationType
    actor: Term | None
    target_event_id: str | None
    scope: str
    polarity: str
    status: TermStatus
    spans: tuple[SourceSpan, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.relation_type, RelationType):
            raise TypeError("relation_type must be RelationType")
        if self.actor is not None and not isinstance(self.actor, Term):
            raise TypeError("actor must be Term or None")
        if self.target_event_id is not None:
            _require_nonempty(self.target_event_id, "target_event_id")
        if not isinstance(self.scope, str):
            raise TypeError("scope must be a string")
        if self.polarity not in {"affirmative", "negative", "unknown"}:
            raise ValueError("invalid relation polarity")
        if not isinstance(self.status, TermStatus):
            raise TypeError("status must be TermStatus")
        if self.status is TermStatus.KNOWN:
            if self.relation_type is not RelationType.OTHER and self.target_event_id is None:
                raise ValueError("known event-bound relations require target_event_id")
            _require_nonempty(self.scope, "scope")
        _validate_spans(self.spans)


@dataclass(frozen=True, slots=True)
class Fact:
    fact_id: str
    entity: Term | None
    metric: Term | None
    period: Period | None
    expression: Expression | None
    event_id: str | None
    relations: tuple[Relation, ...]
    spans: tuple[SourceSpan, ...]
    unresolved: tuple[str, ...] = ()
    version: IRVersion = DEFAULT_FACT_IR_VERSION

    def __post_init__(self) -> None:
        _require_nonempty(self.fact_id, "fact_id")
        if not isinstance(self.version, IRVersion):
            raise TypeError("version must be IRVersion")
        if self.entity is not None and not isinstance(self.entity, Term):
            raise TypeError("entity must be Term or None")
        if self.metric is not None and not isinstance(self.metric, Term):
            raise TypeError("metric must be Term or None")
        if self.period is not None and not isinstance(self.period, Period):
            raise TypeError("period must be Period or None")
        if self.expression is not None and not isinstance(self.expression, Expression):
            raise TypeError("expression must be Expression or None")
        if self.event_id is not None:
            _require_nonempty(self.event_id, "event_id")
        if not (self.entity or self.metric or self.expression or self.event_id):
            raise ValueError("Fact must contain at least one semantic anchor")
        if not isinstance(self.relations, tuple) or any(not isinstance(x, Relation) for x in self.relations):
            raise TypeError("relations must be a tuple of Relation")
        _validate_spans(self.spans)
        if not isinstance(self.unresolved, tuple) or any(not isinstance(x, str) or not x.strip() for x in self.unresolved):
            raise ValueError("unresolved must contain non-empty strings")


@dataclass(frozen=True, slots=True)
class ScopeNode:
    """One fact anchor or one explicitly typed modifier in a scope graph."""

    node_id: str
    node_kind: ScopeNodeKind
    raw_text: str
    spans: tuple[SourceSpan, ...]
    fact_id: str | None = None
    modifier_kind: ModifierKind | None = None
    resolution: ScopeResolution | None = None
    canonical_value: str | None = None

    def __post_init__(self) -> None:
        _require_nonempty(self.node_id, "node_id")
        if not isinstance(self.node_kind, ScopeNodeKind):
            raise TypeError("node_kind must be ScopeNodeKind")
        if not isinstance(self.raw_text, str):
            raise TypeError("raw_text must be a string")
        _validate_spans(self.spans)
        if not self.spans:
            raise ValueError("scope nodes require source provenance")
        if self.node_kind is ScopeNodeKind.FACT:
            _require_nonempty(self.fact_id or "", "fact_id")
            if self.modifier_kind is not None or self.resolution is not None or self.canonical_value is not None:
                raise ValueError("FACT nodes cannot carry modifier fields")
        else:
            if self.fact_id is not None:
                raise ValueError("MODIFIER nodes cannot carry fact_id")
            if not isinstance(self.modifier_kind, ModifierKind):
                raise TypeError("MODIFIER nodes require ModifierKind")
            if not isinstance(self.resolution, ScopeResolution):
                raise TypeError("MODIFIER nodes require ScopeResolution")
            _require_nonempty(self.raw_text, "modifier raw_text")
            if self.canonical_value is not None:
                _require_nonempty(self.canonical_value, "canonical_value")
            if self.resolution is ScopeResolution.RESOLVED:
                _require_nonempty(self.canonical_value or "", "resolved modifier canonical_value")
            if self.resolution is ScopeResolution.UNRESOLVED and self.canonical_value is not None:
                raise ValueError("UNRESOLVED modifiers cannot claim a canonical value")


@dataclass(frozen=True, slots=True)
class ScopeEdge:
    """Directed scope relation; NESTED_IN points from inner to outer modifier."""

    source_node_id: str
    target_node_id: str
    relation: ScopeEdgeType
    spans: tuple[SourceSpan, ...] = ()

    def __post_init__(self) -> None:
        _require_nonempty(self.source_node_id, "source_node_id")
        _require_nonempty(self.target_node_id, "target_node_id")
        if self.source_node_id == self.target_node_id:
            raise ValueError("scope edges cannot point to themselves")
        if not isinstance(self.relation, ScopeEdgeType):
            raise TypeError("relation must be ScopeEdgeType")
        _validate_spans(self.spans)
        if not self.spans:
            raise ValueError("scope edges require source provenance")


@dataclass(frozen=True, slots=True)
class ScopeGraph:
    """A source-bounded graph assigning modifiers to facts without implicit inheritance."""

    graph_id: str
    version: IRVersion
    source_span: SourceSpan
    nodes: tuple[ScopeNode, ...]
    edges: tuple[ScopeEdge, ...]
    unresolved: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _require_nonempty(self.graph_id, "graph_id")
        if not isinstance(self.version, IRVersion):
            raise TypeError("version must be IRVersion")
        if not isinstance(self.source_span, SourceSpan):
            raise TypeError("source_span must be SourceSpan")
        if not isinstance(self.nodes, tuple) or any(not isinstance(x, ScopeNode) for x in self.nodes):
            raise TypeError("nodes must be a tuple of ScopeNode")
        if not isinstance(self.edges, tuple) or any(not isinstance(x, ScopeEdge) for x in self.edges):
            raise TypeError("edges must be a tuple of ScopeEdge")
        if not isinstance(self.unresolved, tuple) or any(not isinstance(x, str) or not x.strip() for x in self.unresolved):
            raise ValueError("unresolved must contain non-empty strings")
        if not self.nodes:
            raise ValueError("ScopeGraph requires at least one node")
        node_map = {node.node_id: node for node in self.nodes}
        if len(node_map) != len(self.nodes):
            raise ValueError("ScopeGraph node IDs must be unique")
        fact_ids = [node.fact_id for node in self.nodes if node.node_kind is ScopeNodeKind.FACT]
        if not fact_ids:
            raise ValueError("ScopeGraph requires at least one FACT node")
        if len(fact_ids) != len(set(fact_ids)):
            raise ValueError("ScopeGraph fact IDs must be unique")

        def validate_span(span: SourceSpan) -> None:
            if (
                span.source_id != self.source_span.source_id
                or span.version_id != self.source_span.version_id
                or span.source_sha256 != self.source_span.source_sha256
                or span.language != self.source_span.language
                or span.block_id != self.source_span.block_id
                or span.quote_id != self.source_span.quote_id
                or span.start < self.source_span.start
                or span.end > self.source_span.end
            ):
                raise ValueError("scope provenance must remain inside one source version and source span")

        for node in self.nodes:
            for span in node.spans:
                validate_span(span)

        seen_edges = set()
        relation_by_pair: dict[tuple[str, str], set[ScopeEdgeType]] = {}
        nested_parent: dict[str, str] = {}
        outgoing: dict[str, list[ScopeEdge]] = {}
        for edge in self.edges:
            if edge.source_node_id not in node_map or edge.target_node_id not in node_map:
                raise ValueError("ScopeGraph edge references an unknown node")
            key = (edge.source_node_id, edge.target_node_id, edge.relation)
            if key in seen_edges:
                raise ValueError("ScopeGraph cannot contain duplicate edges")
            seen_edges.add(key)
            source = node_map[edge.source_node_id]
            target = node_map[edge.target_node_id]
            if edge.relation in {ScopeEdgeType.APPLIES_TO, ScopeEdgeType.INDEPENDENT_OF}:
                if source.node_kind is not ScopeNodeKind.MODIFIER or target.node_kind is not ScopeNodeKind.FACT:
                    raise ValueError("APPLIES_TO and INDEPENDENT_OF must connect MODIFIER to FACT")
                pair = (source.node_id, target.node_id)
                relation_by_pair.setdefault(pair, set()).add(edge.relation)
            elif edge.relation is ScopeEdgeType.NESTED_IN:
                if source.node_kind is not ScopeNodeKind.MODIFIER or target.node_kind is not ScopeNodeKind.MODIFIER:
                    raise ValueError("NESTED_IN must connect MODIFIER to MODIFIER")
                if source.node_id in nested_parent:
                    raise ValueError("a modifier can have only one immediate parent scope")
                nested_parent[source.node_id] = target.node_id
            outgoing.setdefault(edge.source_node_id, []).append(edge)
            for span in edge.spans:
                validate_span(span)

        if any(
            ScopeEdgeType.APPLIES_TO in relations
            and ScopeEdgeType.INDEPENDENT_OF in relations
            for relations in relation_by_pair.values()
        ):
            raise ValueError("a modifier cannot both apply to and be independent of the same Fact")

        for node in self.nodes:
            if node.node_kind is not ScopeNodeKind.MODIFIER:
                continue
            relations = [edge.relation for edge in outgoing.get(node.node_id, ())]
            applies = relations.count(ScopeEdgeType.APPLIES_TO)
            independent = relations.count(ScopeEdgeType.INDEPENDENT_OF)
            if node.resolution is ScopeResolution.RESOLVED and applies + independent < 1:
                raise ValueError("RESOLVED modifier requires an explicit fact relation")
            if applies > 1:
                raise ValueError("V1 modifiers may apply to at most one Fact")
            if node.resolution is ScopeResolution.UNRESOLVED and (applies or independent):
                raise ValueError("UNRESOLVED modifier cannot have resolved fact relations")

        visiting: set[str] = set()
        visited: set[str] = set()

        def visit(node_id: str) -> None:
            if node_id in visiting:
                raise ValueError("NESTED_IN edges must be acyclic")
            if node_id in visited:
                return
            visiting.add(node_id)
            parent = nested_parent.get(node_id)
            if parent is not None:
                visit(parent)
            visiting.remove(node_id)
            visited.add(node_id)

        for node_id in nested_parent:
            visit(node_id)

    @property
    def complete(self) -> bool:
        return not self.unresolved and all(
            node.resolution is not ScopeResolution.UNRESOLVED
            for node in self.nodes
            if node.node_kind is ScopeNodeKind.MODIFIER
        )


@dataclass(frozen=True, slots=True)
class Finding:
    claim_id: str
    field_path: str
    decision: Decision
    reason_code: str
    claim_spans: tuple[SourceSpan, ...]
    evidence_spans: tuple[SourceSpan, ...]
    missing: tuple[str, ...]
    rule_version: str

    def __post_init__(self) -> None:
        for name in ("claim_id", "field_path", "reason_code", "rule_version"):
            _require_nonempty(getattr(self, name), name)
        if not isinstance(self.decision, Decision):
            raise TypeError("decision must be Decision")
        _validate_spans(self.claim_spans, "claim_spans")
        _validate_spans(self.evidence_spans, "evidence_spans")
        if not isinstance(self.missing, tuple) or any(not isinstance(x, str) or not x.strip() for x in self.missing):
            raise ValueError("missing must contain non-empty strings")
        if self.decision is Decision.SUPPORTED:
            if not self.evidence_spans:
                raise ValueError("SUPPORTED findings require at least one evidence span")
            if any(span.quote_id is None for span in self.evidence_spans):
                raise ValueError("SUPPORTED findings require authority-bound quote IDs")


def to_primitive(value: Any) -> Any:
    """Convert immutable IR values into JSON-compatible primitives."""
    if isinstance(value, Enum):
        return value.value
    if is_dataclass(value):
        return {item.name: to_primitive(getattr(value, item.name)) for item in fields(value)}
    if isinstance(value, tuple):
        return [to_primitive(item) for item in value]
    if isinstance(value, list):
        return [to_primitive(item) for item in value]
    if isinstance(value, dict):
        return {str(key): to_primitive(item) for key, item in value.items()}
    return value
