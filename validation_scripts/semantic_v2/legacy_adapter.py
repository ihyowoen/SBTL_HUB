"""Fail-closed adapter from legacy 0.6 fact observations into V2 Fact IR.

The adapter requires an exact decoded-source mapping. It never treats normalized
or rewritten text as original evidence. Legacy modifiers that are not explicitly
mapped to source-located V2 relations remain unresolved.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import re
from typing import Any

from .models import (
    DEFAULT_FACT_IR_VERSION,
    DEFAULT_SCOPE_GRAPH_IR_VERSION,
    Event,
    Fact,
    IRVersion,
    ModifierKind,
    Period,
    Quantity,
    Relation,
    ScopeEdge,
    ScopeGraph,
    ScopeNode,
    ScopeNodeKind,
    ScopeResolution,
    SourceSpan,
    Term,
    TermStatus,
)
from .quantity_parser import QuantityParseResult, QuantityParseStatus, parse_quantity_expression


class AdaptationStatus(str, Enum):
    ADAPTED = "ADAPTED"
    UNRESOLVED = "UNRESOLVED"
    UNMAPPED = "UNMAPPED"


@dataclass(frozen=True, slots=True)
class LegacySourceContext:
    source_id: str
    version_id: str
    source_sha256: str
    language: str
    block_id: str
    quote_id: str | None
    decoded_text: str
    sentence_start: int

    def __post_init__(self) -> None:
        for name in ("source_id", "version_id", "source_sha256", "language", "block_id"):
            if not isinstance(getattr(self, name), str) or not getattr(self, name).strip():
                raise ValueError(f"{name} must be non-empty")
        if not isinstance(self.decoded_text, str):
            raise TypeError("decoded_text must be a string")
        if not isinstance(self.sentence_start, int) or self.sentence_start < 0:
            raise ValueError("sentence_start must be a non-negative integer")


@dataclass(frozen=True, slots=True)
class LegacyFactView:
    """Minimal structural view of claim_fact_binding.Fact."""

    sentence: str
    start: int
    end: int
    label: str = ""
    periods: tuple[Any, ...] = ()
    events: tuple[Any, ...] = ()
    negative: tuple[Any, ...] = ()
    conditions: tuple[Any, ...] = ()
    roles: tuple[Any, ...] = ()
    operands: tuple[Any, ...] = ()
    peers: tuple[Any, ...] = ()
    qualifiers: tuple[Any, ...] = ()
    recurrence: tuple[Any, ...] = ()
    scope: tuple[Any, ...] = ()
    unresolved: tuple[str, ...] = ()

    @classmethod
    def from_object(cls, value: Any) -> "LegacyFactView":
        def tuple_field(name: str) -> tuple:
            raw = getattr(value, name, ()) or ()
            return tuple(raw)

        return cls(
            sentence=getattr(value, "sentence", ""),
            start=getattr(value, "start", -1),
            end=getattr(value, "end", -1),
            label=getattr(value, "label", "") or "",
            periods=tuple_field("periods"),
            events=tuple_field("events"),
            negative=tuple_field("negative"),
            conditions=tuple_field("conditions"),
            roles=tuple_field("roles"),
            operands=tuple_field("operands"),
            peers=tuple_field("peers"),
            qualifiers=tuple_field("qualifiers"),
            recurrence=tuple_field("recurrence"),
            scope=tuple_field("scope"),
            unresolved=tuple_field("unresolved"),
        )


@dataclass(frozen=True, slots=True)
class AdaptationResult:
    status: AdaptationStatus
    fact: Fact | None
    scope_graph: ScopeGraph | None
    quantity_parse: QuantityParseResult | None
    unresolved: tuple[str, ...] = ()
    event: Event | None = None


def _span(context: LegacySourceContext, start: int, end: int) -> SourceSpan:
    return SourceSpan(
        source_id=context.source_id,
        version_id=context.version_id,
        source_sha256=context.source_sha256,
        start=start,
        end=end,
        language=context.language,
        block_id=context.block_id,
        quote_id=context.quote_id,
    )


def _inside(span: SourceSpan, container: SourceSpan) -> bool:
    return (
        span.source_id == container.source_id
        and span.version_id == container.version_id
        and span.source_sha256 == container.source_sha256
        and container.start <= span.start
        and span.end <= container.end
    )


def _term_inside(term: Term | None, sentence_span: SourceSpan, name: str, unresolved: list[str]) -> None:
    if term is None:
        unresolved.append(f"{name}_not_bound")
        return
    if term.status is not TermStatus.KNOWN:
        unresolved.append(f"{name}_not_known")
    if not term.spans or any(not _inside(span, sentence_span) for span in term.spans):
        unresolved.append(f"{name}_source_span_invalid")


def _legacy_has(value: LegacyFactView, field: str) -> bool:
    return bool(getattr(value, field))


def _unmapped_legacy_fields(
    legacy: LegacyFactView,
    *,
    entity: Term | None,
    metric: Term | None,
    period: Period | None,
    event_id: str | None,
    relations: tuple[Relation, ...],
    scope_modifiers: tuple[ScopeNode, ...],
    covered_legacy_fields: tuple[str, ...],
) -> tuple[str, ...]:
    covered = set(covered_legacy_fields)
    unresolved = []
    if legacy.periods and (period is None or "periods" not in covered):
        unresolved.append("legacy_periods_not_mapped")
    if legacy.events and (event_id is None or "events" not in covered):
        unresolved.append("legacy_events_not_mapped")
    relation_fields = ("negative", "conditions", "roles", "operands", "peers")
    if any(_legacy_has(legacy, name) for name in relation_fields):
        if not relations or any(name not in covered for name in relation_fields if _legacy_has(legacy, name)):
            unresolved.append("legacy_relations_not_mapped")
    scope_fields = ("qualifiers", "recurrence", "scope")
    if any(_legacy_has(legacy, name) for name in scope_fields):
        if not scope_modifiers or any(name not in covered for name in scope_fields if _legacy_has(legacy, name)):
            unresolved.append("legacy_scope_not_mapped")
    if entity is None:
        unresolved.append("entity_not_bound")
    if metric is None:
        unresolved.append("metric_not_bound")
    return tuple(dict.fromkeys(unresolved))


def _derive_metric(
    legacy: LegacyFactView,
    context: LegacySourceContext,
    sentence_span: SourceSpan,
    quantity_start: int,
) -> Term | None:
    label = legacy.label.strip()
    if not label:
        return None
    matches = list(re.finditer(re.escape(label), legacy.sentence[:legacy.start]))
    if len(matches) != 1:
        return None
    match = matches[0]
    term_span = _span(
        context,
        context.sentence_start + match.start(),
        context.sentence_start + match.end(),
    )
    if not _inside(term_span, sentence_span):
        return None
    canonical = "metric:" + " ".join(label.split()).casefold()
    return Term("metric", TermStatus.KNOWN, label, canonical, (term_span,))


def adapt_legacy_fact(
    legacy_fact: LegacyFactView | Any,
    *,
    fact_id: str,
    source: LegacySourceContext,
    entity: Term | None = None,
    metric: Term | None = None,
    period: Period | None = None,
    event_id: str | None = None,
    event_definition: Event | None = None,
    relations: tuple[Relation, ...] = (),
    scope_modifiers: tuple[ScopeNode, ...] = (),
    scope_edges: tuple[ScopeEdge, ...] = (),
    covered_legacy_fields: tuple[str, ...] = (),
    accounting_context: bool = False,
    fact_version: IRVersion = DEFAULT_FACT_IR_VERSION,
    scope_version: IRVersion = DEFAULT_SCOPE_GRAPH_IR_VERSION,
) -> AdaptationResult:
    """Adapt one legacy numeric fact only when its original source mapping is exact."""
    legacy = legacy_fact if isinstance(legacy_fact, LegacyFactView) else LegacyFactView.from_object(legacy_fact)
    relations = tuple(relations)
    scope_modifiers = tuple(scope_modifiers)
    scope_edges = tuple(scope_edges)
    covered_legacy_fields = tuple(covered_legacy_fields)
    if not isinstance(legacy.label, str):
        return AdaptationResult(AdaptationStatus.UNMAPPED, None, None, None, ("legacy_metric_label_invalid",))
    if not isinstance(legacy.sentence, str) or not legacy.sentence:
        return AdaptationResult(AdaptationStatus.UNMAPPED, None, None, None, ("legacy_sentence_missing",))
    if (
        not isinstance(legacy.start, int)
        or not isinstance(legacy.end, int)
        or legacy.start < 0
        or legacy.end <= legacy.start
        or legacy.end > len(legacy.sentence)
    ):
        return AdaptationResult(AdaptationStatus.UNMAPPED, None, None, None, ("legacy_quantity_offsets_invalid",))

    sentence_end = source.sentence_start + len(legacy.sentence)
    if sentence_end > len(source.decoded_text):
        return AdaptationResult(AdaptationStatus.UNMAPPED, None, None, None, ("source_sentence_out_of_bounds",))
    if source.decoded_text[source.sentence_start:sentence_end] != legacy.sentence:
        return AdaptationResult(AdaptationStatus.UNMAPPED, None, None, None, ("source_mapping_mismatch",))

    sentence_span = _span(source, source.sentence_start, sentence_end)
    quantity_start = source.sentence_start + legacy.start
    quantity_end = source.sentence_start + legacy.end
    quantity_span = _span(source, quantity_start, quantity_end)
    raw_quantity = legacy.sentence[legacy.start:legacy.end]
    parsed = parse_quantity_expression(
        raw_quantity,
        source_span=quantity_span,
        accounting_context=accounting_context,
    )

    if metric is None:
        metric = _derive_metric(legacy, source, sentence_span, quantity_start)
    unresolved = list(legacy.unresolved)
    _term_inside(entity, sentence_span, "entity", unresolved)
    _term_inside(metric, sentence_span, "metric", unresolved)
    if period is not None:
        if not period.spans or any(not _inside(span, sentence_span) for span in period.spans):
            unresolved.append("period_source_span_invalid")
    for index, relation in enumerate(relations):
        if not relation.spans or any(not _inside(span, sentence_span) for span in relation.spans):
            unresolved.append(f"relation_source_span_invalid:{index}")
    if event_id is not None:
        if event_definition is None or event_definition.event_id != event_id:
            unresolved.append("event_definition_not_bound")
        elif not event_definition.spans or any(not _inside(span, sentence_span) for span in event_definition.spans):
            unresolved.append("event_source_span_invalid")
    elif event_definition is not None:
        unresolved.append("event_id_not_bound")
    if source.quote_id is None:
        unresolved.append("source_quote_id_missing")
    if parsed.status is not QuantityParseStatus.PARSED:
        unresolved.extend(parsed.unresolved or (f"quantity_{parsed.status.value.lower()}",))
    unresolved.extend(_unmapped_legacy_fields(
        legacy,
        entity=entity,
        metric=metric,
        period=period,
        event_id=event_id,
        relations=relations,
        scope_modifiers=scope_modifiers,
        covered_legacy_fields=covered_legacy_fields,
    ))

    fact = Fact(
        fact_id=fact_id,
        entity=entity,
        metric=metric,
        period=period,
        expression=parsed.expression,
        event_id=event_id,
        relations=relations,
        spans=(sentence_span,),
        unresolved=tuple(dict.fromkeys(unresolved)),
        version=fact_version,
    )
    fact_node = ScopeNode(
        node_id=f"fact:{fact_id}",
        node_kind=ScopeNodeKind.FACT,
        raw_text="",
        spans=(sentence_span,),
        fact_id=fact_id,
    )
    modifiers = list(scope_modifiers)
    edges = list(scope_edges)
    legacy_scope_unmapped = any(_legacy_has(legacy, name) for name in ("qualifiers", "recurrence", "scope")) and (
        not scope_modifiers
        or any(name not in set(covered_legacy_fields) for name in ("qualifiers", "recurrence", "scope") if _legacy_has(legacy, name))
    )
    legacy_relations_unmapped = any(_legacy_has(legacy, name) for name in ("negative", "conditions", "roles", "operands", "peers")) and (
        not relations
        or any(name not in set(covered_legacy_fields) for name in ("negative", "conditions", "roles", "operands", "peers") if _legacy_has(legacy, name))
    )
    if legacy_scope_unmapped or legacy_relations_unmapped:
        reason = "legacy_scope_not_mapped" if legacy_scope_unmapped else "legacy_relation_not_mapped"
        modifiers.append(ScopeNode(
            node_id=f"modifier:unresolved:{fact_id}",
            node_kind=ScopeNodeKind.MODIFIER,
            raw_text=legacy.sentence,
            spans=(sentence_span,),
            modifier_kind=ModifierKind.OTHER,
            resolution=ScopeResolution.UNRESOLVED,
        ))
        if reason not in unresolved:
            unresolved.append(reason)
            fact = Fact(
                fact_id=fact.fact_id,
                entity=fact.entity,
                metric=fact.metric,
                period=fact.period,
                expression=fact.expression,
                event_id=fact.event_id,
                relations=fact.relations,
                spans=fact.spans,
                unresolved=tuple(dict.fromkeys(unresolved)),
                version=fact.version,
            )
    try:
        graph = ScopeGraph(
            graph_id=f"scope:{fact_id}",
            version=scope_version,
            source_span=sentence_span,
            nodes=(fact_node, *modifiers),
            edges=tuple(edges),
        )
    except (TypeError, ValueError) as exc:
        return AdaptationResult(
            AdaptationStatus.UNMAPPED, fact, None, parsed,
            tuple(dict.fromkeys(unresolved + [f"scope_graph_invalid:{type(exc).__name__}"])),
        )

    final_unresolved = tuple(dict.fromkeys(unresolved))
    status = (
        AdaptationStatus.ADAPTED
        if not final_unresolved and graph.complete and parsed.status is QuantityParseStatus.PARSED
        else AdaptationStatus.UNRESOLVED
    )
    return AdaptationResult(status, fact, graph, parsed, final_unresolved, event_definition)
