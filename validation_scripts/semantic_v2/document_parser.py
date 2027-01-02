"""Lossless Markdown-oriented document block parser.

The parser classifies physical document structure without rewriting source text.
All offsets are half-open Unicode-code-point offsets into the decoded source.
Ambiguous line-leading symbols are preserved as ambiguous blocks, not guessed.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from hashlib import sha256
import re

from .models import SourceSpan


class BlockKind(str, Enum):
    BLANK = "blank"
    HEADING = "heading"
    LIST_ITEM = "list_item"
    BLOCKQUOTE = "blockquote"
    PARAGRAPH = "paragraph"
    FENCED_CODE = "fenced_code"
    TABLE = "table"
    THEMATIC_BREAK = "thematic_break"
    AMBIGUOUS_PREFIX = "ambiguous_prefix"


@dataclass(frozen=True, slots=True)
class ParserIssue:
    code: str
    message: str
    span: SourceSpan | None = None


@dataclass(frozen=True, slots=True)
class DocumentLine:
    line_number: int
    span: SourceSpan
    content_span: SourceSpan | None
    marker_span: SourceSpan | None
    ending: str


@dataclass(frozen=True, slots=True)
class TableCell:
    row_index: int
    column_index: int
    row_kind: str
    span: SourceSpan | None
    trimmed_span: SourceSpan | None
    empty_at: int | None
    cell_id: str


@dataclass(frozen=True, slots=True)
class DocumentBlock:
    block_id: str
    kind: BlockKind
    span: SourceSpan
    content_span: SourceSpan | None
    lines: tuple[DocumentLine, ...]
    marker_spans: tuple[SourceSpan, ...]
    cells: tuple[TableCell, ...]
    attributes: tuple[tuple[str, str], ...]


@dataclass(frozen=True, slots=True)
class ParsedDocument:
    source_id: str
    version_id: str
    language: str
    encoding: str
    source_sha256: str
    source_text: str
    blocks: tuple[DocumentBlock, ...]
    issues: tuple[ParserIssue, ...]

    def slice(self, span: SourceSpan) -> str:
        if span.source_id != self.source_id or span.version_id != self.version_id:
            raise ValueError("span belongs to a different source version")
        if span.source_sha256 != self.source_sha256:
            raise ValueError("span source hash does not match this document")
        span.validate_against(self.source_text)
        return self.source_text[span.start:span.end]

    def assert_lossless(self) -> None:
        """Raise unless block spans partition the decoded source exactly."""
        cursor = 0
        for block in self.blocks:
            if block.span.start != cursor:
                raise AssertionError(
                    f"document gap/overlap before {block.block_id}: {cursor} != {block.span.start}"
                )
            if block.span.end > len(self.source_text):
                raise AssertionError(f"block {block.block_id} exceeds source length")
            self.slice(block.span)
            for nested in (block.content_span, *block.marker_spans):
                if nested is not None:
                    if nested.block_id != block.block_id or nested.start < block.span.start or nested.end > block.span.end:
                        raise AssertionError("block child span escapes its parent")
                    self.slice(nested)
            line_cursor = block.span.start
            for line in block.lines:
                if line.span.start != line_cursor or line.span.end > block.span.end:
                    raise AssertionError("line spans do not partition their block")
                self.slice(line.span)
                for nested in (line.content_span, line.marker_span):
                    if nested is not None:
                        if nested.block_id != block.block_id or nested.start < line.span.start or nested.end > line.span.end:
                            raise AssertionError("line child span escapes its line")
                        self.slice(nested)
                line_cursor = line.span.end
            if line_cursor != block.span.end:
                raise AssertionError("line spans do not cover their block")
            for cell in block.cells:
                if cell.row_index >= len(block.lines):
                    raise AssertionError("table cell row is outside its block")
                row = block.lines[cell.row_index].span
                for nested in (cell.span, cell.trimmed_span):
                    if nested is not None:
                        if nested.block_id != block.block_id or nested.cell_id != cell.cell_id or nested.start < row.start or nested.end > row.end:
                            raise AssertionError("table cell span escapes its row")
                        self.slice(nested)
                if cell.trimmed_span is not None and (cell.span is None or cell.trimmed_span.start < cell.span.start or cell.trimmed_span.end > cell.span.end):
                    raise AssertionError("trimmed cell span escapes raw cell")
                if cell.span is None and cell.empty_at is None:
                    raise AssertionError("empty table cell has no source offset")
                if cell.empty_at is not None and not row.start <= cell.empty_at <= row.end:
                    raise AssertionError("empty table cell offset escapes its row")
                if cell.span is not None and cell.empty_at is not None:
                    raise AssertionError("non-empty table cell cannot also have an empty offset")
            cursor = block.span.end
        if cursor != len(self.source_text):
            raise AssertionError(f"uncovered source tail: {cursor}..{len(self.source_text)}")


@dataclass(frozen=True, slots=True)
class _RawLine:
    number: int
    start: int
    content_end: int
    end: int
    ending: str


_FENCE_OPEN = re.compile(r"^ {0,3}((?:\x60{3,}|~{3,}))(.*)$")
_FENCE_CLOSE = re.compile(r"^ {0,3}(\x60{3,}|~{3,})[ \t]*$")
_HEADING = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]+|$)(.*)$")
_UNORDERED = re.compile(r"^ {0,3}(?P<marker>[-+*])(?P<space>[ \t]+)(?P<body>.*)$")
_ORDERED = re.compile(r"^ {0,3}(?P<marker>[0-9]{1,9}[.)])(?P<space>[ \t]+)(?P<body>.*)$")
_THEMATIC = re.compile(r"^ {0,3}(?:(?:\*[ \t]*){3,}|(?:-[ \t]*){3,}|(?:_[ \t]*){3,})$")
_ALIGNMENT_CELL = re.compile(r"^:?-{3,}:?$")


def _scan_lines(text: str) -> list[_RawLine]:
    lines: list[_RawLine] = []
    start = 0
    number = 1
    while start < len(text):
        cursor = start
        while cursor < len(text) and text[cursor] not in "\r\n":
            cursor += 1
        content_end = cursor
        if cursor == len(text):
            end = cursor
            ending = ""
        elif text[cursor] == "\r" and cursor + 1 < len(text) and text[cursor + 1] == "\n":
            end = cursor + 2
            ending = "\r\n"
        else:
            end = cursor + 1
            ending = text[cursor:end]
        lines.append(_RawLine(number, start, content_end, end, ending))
        number += 1
        start = end
    return lines


def _line_text(text: str, line: _RawLine) -> str:
    return text[line.start:line.content_end]


def _make_span(
    source_id: str,
    version_id: str,
    source_hash: str,
    language: str,
    block_id: str,
    start: int,
    end: int,
    cell_id: str | None = None,
) -> SourceSpan | None:
    if end <= start:
        return None
    return SourceSpan(
        source_id=source_id,
        version_id=version_id,
        source_sha256=source_hash,
        start=start,
        end=end,
        language=language,
        block_id=block_id,
        cell_id=cell_id,
    )


def _backtick_run_end(line: str, start: int) -> int:
    end = start
    while end < len(line) and line[end] == "\x60":
        end += 1
    return end


def _has_matching_backtick(line: str, start: int, run: int) -> bool:
    index = start
    while index < len(line):
        if line[index] == "\x60":
            end = _backtick_run_end(line, index)
            if end - index == run:
                return True
            index = end
        else:
            index += 1
    return False


def _pipe_positions(line: str) -> list[int]:
    positions: list[int] = []
    index = 0
    code_ticks = 0
    while index < len(line):
        char = line[index]
        if char == "\\" and code_ticks == 0:
            index += 2
            continue
        if char == "\x60":
            end = _backtick_run_end(line, index)
            run = end - index
            if code_ticks == 0:
                if _has_matching_backtick(line, end, run):
                    code_ticks = run
            elif code_ticks == run:
                code_ticks = 0
            index = end
            continue
        if char == "|" and code_ticks == 0:
            positions.append(index)
        index += 1
    return positions


def _pipe_ranges(line: str) -> list[tuple[int, int]]:
    positions = _pipe_positions(line)
    if not positions:
        return [(0, len(line))]
    left = positions[0] + 1 if not line[:positions[0]].strip() else 0
    right = positions[-1] if not line[positions[-1] + 1:].strip() else len(line)
    # A lone boundary cannot also close the row. Adjacent separators
    # delimit empty cells, including at the first content offset.
    right = max(left, right)
    inner = [position for position in positions if left <= position < right]
    ranges: list[tuple[int, int]] = []
    cursor = left
    for position in inner:
        ranges.append((cursor, position))
        cursor = position + 1
    ranges.append((cursor, right))
    return ranges


def _is_pipe_row(line: str) -> bool:
    return bool(line.strip()) and len(_pipe_positions(line)) >= 1


def _is_alignment_row(line: str, width: int) -> bool:
    if not _is_pipe_row(line):
        return False
    ranges = _pipe_ranges(line)
    if len(ranges) != width:
        return False
    cells = [line[start:end].strip() for start, end in ranges]
    return all(_ALIGNMENT_CELL.fullmatch(cell) for cell in cells)


_QUALIFIER = r"^(?:약|대략|최소|최대)"
_QUALIFIED_NUMBER = re.compile(_QUALIFIER + r"\s*(?=[\d(（\[+−±-])")
_SEPARATE_QUALIFIER = re.compile(_QUALIFIER + r"\s")


def _quote_prefix(line: str) -> tuple[str, int] | None:
    match = re.match(r"^ {0,3}>(?P<space>[ \t]?)(?P<body>.*)$", line)
    if not match:
        return None
    body = match["body"]
    candidate = body.lstrip()
    first = candidate[:1]
    marker_end = match.end("space") + (len(body) - len(candidate))
    if first.isdigit() or first in {"=", "<", ">", "(", "（", "[", "{", "±", "≈", "~", "∼", "△", "▲"}:
        return "ambiguous", marker_end
    if first in {"+", "-", "−"}:
        remainder = candidate[1:].lstrip()
        if remainder[:1].isdigit() or remainder[:1] in {"(", "（", "[", "{", "±", "≈", "~", "∼"}:
            return "ambiguous", marker_end
        if re.match(r"^[+-][ \t]+", candidate):
            return "quote", marker_end
        return "ambiguous", marker_end
    if _QUALIFIED_NUMBER.match(candidate):
        return "ambiguous", marker_end
    return "quote", marker_end


def _list_prefix(line: str) -> tuple[str, int, str] | None:
    unordered = _UNORDERED.match(line)
    if unordered:
        body = unordered["body"]
        candidate = body.lstrip()
        first = candidate[:1]
        # Preserve the conservative list hold even for a split quantity.
        qualified_prefix = _QUALIFIED_NUMBER.match(candidate) or _SEPARATE_QUALIFIER.match(candidate)
        if first in {"0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "+", "-", "−", "±", "≈", "~", "∼", "(", "（", "[", "{", "△", "▲"} or qualified_prefix:
            return "ambiguous", unordered.end("body") - len(body), unordered["marker"]
        return "list", unordered.end("body") - len(body), unordered["marker"]
    ordered = _ORDERED.match(line)
    if ordered:
        return "list", ordered.end("body") - len(ordered["body"]), ordered["marker"]
    return None


def _special_kind(text: str, next_text: str | None = None) -> tuple[BlockKind, dict[str, str], int | None, int | None]:
    if not text.strip():
        return BlockKind.BLANK, {}, None, None
    fence = _FENCE_OPEN.match(text)
    if fence and not (fence[1].startswith("`") and "`" in fence[2]):
        return BlockKind.FENCED_CODE, {"fence": fence[1], "info": fence[2].strip()}, 0, fence.end(1)
    heading = _HEADING.match(text)
    if heading:
        return BlockKind.HEADING, {"level": str(len(heading[1]))}, 0, heading.start(2)
    if _THEMATIC.fullmatch(text):
        return BlockKind.THEMATIC_BREAK, {}, 0, len(text)
    quote = _quote_prefix(text)
    if quote:
        kind, marker_end = quote
        if kind == "ambiguous":
            return BlockKind.AMBIGUOUS_PREFIX, {"candidate": "blockquote_or_comparator"}, 0, marker_end
        return BlockKind.BLOCKQUOTE, {}, 0, marker_end
    list_prefix = _list_prefix(text)
    if list_prefix:
        kind, marker_end, marker = list_prefix
        if kind == "ambiguous":
            return BlockKind.AMBIGUOUS_PREFIX, {"candidate": "list_marker_or_unary_operator"}, 0, marker_end
        return BlockKind.LIST_ITEM, {"marker": marker}, 0, marker_end
    if next_text is not None and _is_pipe_row(text) and _is_alignment_row(next_text, len(_pipe_ranges(text))):
        return BlockKind.TABLE, {}, None, None
    return BlockKind.PARAGRAPH, {}, None, None


def _build_block(
    *,
    text: str,
    lines: list[_RawLine],
    indexes: list[int],
    source_id: str,
    version_id: str,
    language: str,
    source_hash: str,
    block_number: int,
    kind: BlockKind,
    attributes: dict[str, str] | None = None,
    marker_ranges: dict[int, tuple[int, int]] | None = None,
    content_starts: dict[int, int] | None = None,
    content_override: tuple[int, int] | None = None,
    cells: tuple[TableCell, ...] = (),
) -> DocumentBlock:
    block_id = f"b{block_number:06d}"
    raw_lines = [lines[index] for index in indexes]
    block_start = raw_lines[0].start
    block_end = raw_lines[-1].end
    block_span = SourceSpan(
        source_id, version_id, source_hash, block_start, block_end, language, block_id
    )
    line_parts: list[DocumentLine] = []
    marker_spans: list[SourceSpan] = []
    marker_ranges = marker_ranges or {}
    content_starts = content_starts or {}
    for raw_line in raw_lines:
        marker = marker_ranges.get(raw_line.number)
        marker_span = None
        if marker is not None:
            marker_span = _make_span(
                source_id, version_id, source_hash, language, block_id, marker[0], marker[1]
            )
            if marker_span is not None:
                marker_spans.append(marker_span)
        content_start = content_starts.get(raw_line.number, raw_line.start)
        content_span = _make_span(
            source_id, version_id, source_hash, language, block_id,
            content_start, raw_line.content_end,
        )
        line_span = SourceSpan(
            source_id, version_id, source_hash, raw_line.start, raw_line.end, language, block_id
        )
        line_parts.append(DocumentLine(raw_line.number, line_span, content_span, marker_span, raw_line.ending))
    if content_override is not None:
        content_span = _make_span(
            source_id, version_id, source_hash, language, block_id,
            content_override[0], content_override[1],
        )
    elif kind in {BlockKind.BLANK, BlockKind.BLOCKQUOTE}:
        content_span = None
    else:
        first_content = content_starts.get(raw_lines[0].number, raw_lines[0].start)
        content_span = _make_span(
            source_id, version_id, source_hash, language,
            block_id, first_content, raw_lines[-1].content_end,
        )
    return DocumentBlock(
        block_id=block_id,
        kind=kind,
        span=block_span,
        content_span=content_span,
        lines=tuple(line_parts),
        marker_spans=tuple(marker_spans),
        cells=cells,
        attributes=tuple(sorted((attributes or {}).items())),
    )


def _build_table_cells(
    text: str,
    raw_lines: list[_RawLine],
    source_id: str,
    version_id: str,
    language: str,
    source_hash: str,
    block_id: str,
) -> tuple[TableCell, ...]:
    cells: list[TableCell] = []
    for row_index, raw_line in enumerate(raw_lines):
        line = text[raw_line.start:raw_line.content_end]
        row_kind = "header" if row_index == 0 else "alignment" if row_index == 1 else "body"
        for column_index, (local_start, local_end) in enumerate(_pipe_ranges(line)):
            start = raw_line.start + local_start
            end = raw_line.start + local_end
            cell_id = f"{block_id}:r{row_index}:c{column_index}"
            raw_span = _make_span(
                source_id, version_id, source_hash, language, block_id, start, end, cell_id
            )
            trimmed_start = start
            trimmed_end = end
            while trimmed_start < trimmed_end and text[trimmed_start].isspace():
                trimmed_start += 1
            while trimmed_end > trimmed_start and text[trimmed_end - 1].isspace():
                trimmed_end -= 1
            trimmed_span = _make_span(
                source_id, version_id, source_hash, language, block_id,
                trimmed_start, trimmed_end, cell_id,
            )
            cells.append(TableCell(
                row_index, column_index, row_kind, raw_span, trimmed_span,
                start if raw_span is None else None, cell_id,
            ))
    return tuple(cells)


def parse_bytes(
    source_bytes: bytes,
    *,
    source_id: str,
    version_id: str,
    language: str = "und",
    encoding: str = "utf-8",
) -> ParsedDocument:
    if not isinstance(source_bytes, bytes):
        raise TypeError("source_bytes must be bytes")
    text = source_bytes.decode(encoding, errors="strict")
    return _parse_decoded(
        text, source_bytes, source_id=source_id, version_id=version_id,
        language=language, encoding=encoding,
    )


def parse_text(
    source_text: str,
    *,
    source_id: str,
    version_id: str,
    language: str = "und",
    encoding: str = "utf-8",
    original_bytes: bytes | None = None,
) -> ParsedDocument:
    if not isinstance(source_text, str):
        raise TypeError("source_text must be str")
    if original_bytes is not None and not isinstance(original_bytes, bytes):
        raise TypeError("original_bytes must be bytes or None")
    encoded = source_text.encode(encoding, errors="strict") if original_bytes is None else original_bytes
    if encoded.decode(encoding, errors="strict") != source_text:
        raise ValueError("original_bytes do not decode to source_text under the declared encoding")
    return _parse_decoded(
        source_text, encoded, source_id=source_id, version_id=version_id,
        language=language, encoding=encoding,
    )


def _parse_decoded(
    text: str,
    source_bytes: bytes,
    *,
    source_id: str,
    version_id: str,
    language: str,
    encoding: str,
) -> ParsedDocument:
    for name, value in (("source_id", source_id), ("version_id", version_id), ("language", language)):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{name} must be a non-empty string")
    source_hash = sha256(source_bytes).hexdigest()
    raw_lines = _scan_lines(text)
    blocks: list[DocumentBlock] = []
    issues: list[ParserIssue] = []
    index = 0
    while index < len(raw_lines):
        current = raw_lines[index]
        current_text = _line_text(text, current)
        next_text = _line_text(text, raw_lines[index + 1]) if index + 1 < len(raw_lines) else None
        kind, attributes, marker_start, marker_end = _special_kind(current_text, next_text)
        block_number = len(blocks) + 1
        indexes: list[int]
        marker_ranges: dict[int, tuple[int, int]] = {}
        content_starts: dict[int, int] = {}
        content_override = None
        cells: tuple[TableCell, ...] = ()
        issue_code = None

        if kind == BlockKind.FENCED_CODE:
            fence = attributes["fence"]
            fence_char = fence[0]
            fence_len = len(fence)
            close_index = None
            for candidate in range(index + 1, len(raw_lines)):
                candidate_text = _line_text(text, raw_lines[candidate])
                close = _FENCE_CLOSE.fullmatch(candidate_text)
                if close and close[1][0] == fence_char and len(close[1]) >= fence_len:
                    close_index = candidate
                    break
            last = close_index if close_index is not None else len(raw_lines) - 1
            indexes = list(range(index, last + 1))
            marker_ranges[current.number] = (current.start + marker_start, current.start + (marker_end or marker_start))
            if close_index is not None:
                closer = raw_lines[close_index]
                marker_ranges[closer.number] = (closer.start, closer.content_end)
                body_start = current.end
                body_end = closer.start
            else:
                body_start = current.end
                body_end = raw_lines[last].end
                issue_code = "UNCLOSED_FENCE"
                attributes["closed"] = "false"
            content_override = (body_start, body_end)
        elif kind == BlockKind.TABLE:
            last = index + 2
            while last < len(raw_lines):
                row = _line_text(text, raw_lines[last])
                # Use the same block precedence as paragraph parsing.
                # No lookahead here: an alignment-like body is still a row.
                if not _is_pipe_row(row) or _special_kind(row)[0] != BlockKind.PARAGRAPH:
                    break
                last += 1
            indexes = list(range(index, last))
            cells = _build_table_cells(
                text, [raw_lines[item] for item in indexes], source_id, version_id,
                language, source_hash, f"b{block_number:06d}",
            )
        elif kind == BlockKind.BLOCKQUOTE:
            last = index + 1
            while last < len(raw_lines):
                next_line = _line_text(text, raw_lines[last])
                next_quote = _quote_prefix(next_line)
                if not next_quote or next_quote[0] != "quote":
                    break
                last += 1
            indexes = list(range(index, last))
            for item in indexes:
                raw_line = raw_lines[item]
                quote = _quote_prefix(_line_text(text, raw_line))
                if quote:
                    marker_end_for_line = quote[1]
                    marker_ranges[raw_line.number] = (raw_line.start, raw_line.start + marker_end_for_line)
                    content_starts[raw_line.number] = raw_line.start + marker_end_for_line
        elif kind == BlockKind.LIST_ITEM:
            indexes = [index]
            prefix = _list_prefix(current_text)
            if prefix:
                marker_end_for_line = prefix[1]
                marker_ranges[current.number] = (current.start, current.start + marker_end_for_line)
                content_starts[current.number] = current.start + marker_end_for_line
        elif kind == BlockKind.AMBIGUOUS_PREFIX:
            indexes = [index]
            if marker_start is not None and marker_end is not None:
                marker_ranges[current.number] = (current.start + marker_start, current.start + marker_end)
                content_starts[current.number] = current.start + marker_end
            issue_code = "AMBIGUOUS_LINE_PREFIX"
        elif kind == BlockKind.HEADING:
            indexes = [index]
            marker_ranges[current.number] = (current.start + (marker_start or 0), current.start + (marker_end or 0))
            content_starts[current.number] = current.start + (marker_end or 0)
        elif kind in {BlockKind.BLANK, BlockKind.THEMATIC_BREAK}:
            indexes = [index]
            if kind == BlockKind.THEMATIC_BREAK:
                marker_ranges[current.number] = (current.start, current.content_end)
        else:
            last = index + 1
            while last < len(raw_lines):
                candidate = raw_lines[last]
                candidate_text = _line_text(text, candidate)
                following = _line_text(text, raw_lines[last + 1]) if last + 1 < len(raw_lines) else None
                candidate_kind, _, _, _ = _special_kind(candidate_text, following)
                if candidate_kind != BlockKind.PARAGRAPH:
                    break
                last += 1
            indexes = list(range(index, last))

        block = _build_block(
            text=text, lines=raw_lines, indexes=indexes,
            source_id=source_id, version_id=version_id, language=language,
            source_hash=source_hash, block_number=block_number, kind=kind,
            attributes=attributes, marker_ranges=marker_ranges,
            content_starts=content_starts, content_override=content_override, cells=cells,
        )
        blocks.append(block)
        if issue_code:
            issues.append(ParserIssue(issue_code, "The source marker is preserved but not interpreted as a semantic fact.", block.span))
        index = indexes[-1] + 1

    parsed = ParsedDocument(
        source_id=source_id,
        version_id=version_id,
        language=language,
        encoding=encoding,
        source_sha256=source_hash,
        source_text=text,
        blocks=tuple(blocks),
        issues=tuple(issues),
    )
    parsed.assert_lossless()
    return parsed
