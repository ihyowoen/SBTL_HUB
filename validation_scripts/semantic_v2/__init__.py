"""Versioned semantic IR and lossless document parsing primitives."""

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
from .models import (
    Decision,
    Event,
    Expression,
    ExpressionKind,
    Fact,
    FieldRef,
    Finding,
    IRVersion,
    Period,
    Quantity,
    Relation,
    RelationType,
    SourceSpan,
    Term,
    TermStatus,
    Transition,
    to_primitive,
)

__all__ = [
    "BlockKind", "Decision", "DocumentBlock", "DocumentLine", "Event",
    "Expression", "ExpressionKind", "Fact", "FieldRef", "Finding", "IRVersion", "ParsedDocument",
    "ParserIssue", "Period", "Quantity", "Relation", "RelationType", "SourceSpan",
    "TableCell", "Term", "TermStatus", "Transition", "parse_bytes", "parse_text",
    "to_primitive",
]
