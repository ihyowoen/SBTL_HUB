"""Versioned semantic IR, lossless parsers, and isolated comparison primitives."""

from .models import (
    DEFAULT_FACT_IR_VERSION,
    DEFAULT_SCOPE_GRAPH_IR_VERSION,
    Decision,
    Event,
    Expression,
    ExpressionKind,
    Fact,
    FieldRef,
    Finding,
    IRVersion,
    ModifierKind,
    Period,
    Quantity,
    Relation,
    RelationType,
    ScopeEdge,
    ScopeEdgeType,
    ScopeGraph,
    ScopeNode,
    ScopeNodeKind,
    ScopeResolution,
    SourceSpan,
    Term,
    TermStatus,
    Transition,
    to_primitive,
)
from .document_parser import (
    BlockKind,
    DocumentBlock,
    DocumentLine,
    ParsedDocument,
    ParserIssue,
    TableCell,
    parse_bytes,
    parse_text,
)
from .quantity_parser import (
    QuantityParseResult,
    QuantityParseStatus,
    QuantityToken,
    QuantityTokenKind,
    parse_quantity_expression,
)
from .scope_graph import (
    fact_node,
    independent_modifiers_for_fact,
    modifiers_for_fact,
    scope_signature,
)
from .comparison import compare_facts
from .legacy_adapter import (
    AdaptationResult,
    AdaptationStatus,
    LegacyFactView,
    LegacySourceContext,
    adapt_legacy_fact,
)

__all__ = [
    "AdaptationResult", "AdaptationStatus", "BlockKind", "DEFAULT_FACT_IR_VERSION", "DEFAULT_SCOPE_GRAPH_IR_VERSION", "Decision", "DocumentBlock", "DocumentLine", "Event",
    "Expression", "ExpressionKind", "Fact", "FieldRef", "Finding", "IRVersion",
    "LegacyFactView", "LegacySourceContext", "ModifierKind", "ParsedDocument", "ParserIssue", "Period", "Quantity",
    "QuantityParseResult", "QuantityParseStatus", "QuantityToken",
    "QuantityTokenKind", "Relation", "RelationType", "ScopeEdge",
    "ScopeEdgeType", "ScopeGraph", "ScopeNode", "ScopeNodeKind",
    "ScopeResolution", "SourceSpan", "TableCell", "Term", "TermStatus",
    "Transition", "adapt_legacy_fact", "compare_facts", "fact_node", "independent_modifiers_for_fact",
    "modifiers_for_fact", "parse_bytes", "parse_quantity_expression",
    "parse_text", "scope_signature", "to_primitive",
]
