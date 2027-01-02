"""Lossless source-structure regressions for the V2 document parser."""
from hashlib import sha256
import unittest

from validation_scripts.semantic_v2.document_parser import (
    BlockKind,
    parse_bytes,
    parse_text,
)


class DocumentParserTests(unittest.TestCase):
    def test_empty_columns_keep_exact_indices_and_offsets(self):
        from itertools import product
        for width in range(2, 6):
            header = "|H" * width + "|\r\n" + "|---" * width + "|\r\n"
            for values in product(("", "💡", "a\\|b"), repeat=width):
                row = "|" + "|".join(values) + "|"
                doc = self.parse(header + row)
                cells = [c for c in doc.blocks[0].cells if c.row_kind == "body"]
                self.assertEqual(len(cells), width, row)
                cursor = len(header) + 1
                for i, (value, cell) in enumerate(zip(values, cells)):
                    self.assertEqual(cell.column_index, i)
                    if value:
                        self.assertEqual(doc.slice(cell.span), value)
                        self.assertEqual(cell.span.start, cursor)
                    else:
                        self.assertIsNone(cell.span)
                        self.assertEqual(cell.empty_at, cursor)
                    cursor += len(value) + 1

    def test_table_yields_to_block_starts_with_pipes(self):
        header = "a|b\n---|---\n1|2\n"
        for suffix, kind in [
            ("# Caveat | no approval", BlockKind.HEADING),
            ("- heading | value", BlockKind.LIST_ITEM),
            ("> note | details", BlockKind.BLOCKQUOTE),
            ("> 약3억원 | y", BlockKind.AMBIGUOUS_PREFIX),
            ("```text|example\nx|y\n```", BlockKind.FENCED_CODE),
        ]:
            doc = self.parse(header + suffix)
            self.assertEqual([b.kind for b in doc.blocks], [BlockKind.TABLE, kind])
            self.assertEqual(doc.slice(doc.blocks[0].span), header)
            self.assertEqual(doc.slice(doc.blocks[1].span), suffix)
            self.assertFalse(any(i.code == "UNCLOSED_FENCE" for i in doc.issues))

    def test_backtick_info_cannot_swallow_prose(self):
        for n in (3, 4, 8):
            ticks = chr(96) * n
            doc = self.parse(ticks + "a`b" + ticks + "\nActual claim")
            self.assertEqual(doc.blocks[0].kind, BlockKind.PARAGRAPH)
            self.assertFalse(doc.issues)
        self.assertEqual(self.parse("~~~a`b\nx\n~~~").blocks[0].kind, BlockKind.FENCED_CODE)

    def test_qualified_numbers_share_prefix_rules(self):
        for word in ("약", "대략", "최소", "최대"):
            for space in ("", " ", "\t"):
                for prefix in ("> ", "- ", "+ "):
                    doc = self.parse(prefix + word + space + "3억원")
                    self.assertEqual(doc.blocks[0].kind, BlockKind.AMBIGUOUS_PREFIX)
                    self.assertEqual(doc.issues[0].code, "AMBIGUOUS_LINE_PREFIX")
        self.assertEqual(self.parse("> 약속").blocks[0].kind, BlockKind.BLOCKQUOTE)

    def test_single_column_table_requires_pipe_alignment(self):
        doc = self.parse("| Value |\n| :---: |\n| 3억원 |\n||")
        self.assertEqual(doc.blocks[0].kind, BlockKind.TABLE)
        self.assertEqual([c.row_kind for c in doc.blocks[0].cells],
                         ["header", "alignment", "body", "body"])
        self.assertEqual(doc.slice(doc.blocks[0].cells[2].trimmed_span), "3억원")
        for text in ("A | B\n---", "A | B\n|---|", "| A |\n---|---"):
            self.assertNotEqual(self.parse(text).blocks[0].kind, BlockKind.TABLE)

    def parse(self, text):
        return parse_text(
            text,
            source_id="synthetic-source",
            version_id="v1",
            language="ko",
        )

    def test_blocks_partition_original_text_without_rewriting(self):
        fence = chr(96) * 3
        source = (
            "# 요약\r\n"
            "- 투자액은 -3억원이다.\r\n"
            "-3억원은 음수다.\r\n"
            ">동부 공장은 최대 63 MW이다.\r\n"
            "> 63 MW 비교 후보\r\n"
            "| 지표 | 값 |\r\n"
            "| --- | --- |\r\n"
            "| 매출 | 20억원 |\r\n"
            + fence + "text\r\n"
            "-3억원 > 2억원\r\n"
            + fence + "\r\n"
            "본문의 비교: 3억원 > 2억원이다.\r\n"
        )
        parsed = self.parse(source)
        parsed.assert_lossless()
        self.assertEqual("".join(parsed.slice(block.span) for block in parsed.blocks), source)
        self.assertEqual(parsed.source_sha256, sha256(source.encode("utf-8")).hexdigest())
        self.assertEqual(parsed.source_text, source)

    def test_heading_marker_and_content_have_separate_exact_spans(self):
        parsed = self.parse("  ## 제목\r\n")
        heading = parsed.blocks[0]
        self.assertEqual(heading.kind, BlockKind.HEADING)
        self.assertEqual(parsed.slice(heading.marker_spans[0]), "  ## ")
        self.assertEqual(parsed.slice(heading.content_span), "제목")

    def test_list_marker_is_not_confused_with_adjacent_negative_number(self):
        parsed = self.parse("- 투자액은 -3억원이다.\n-3억원은 음수다.\n")
        self.assertEqual(parsed.blocks[0].kind, BlockKind.LIST_ITEM)
        self.assertEqual(parsed.blocks[1].kind, BlockKind.PARAGRAPH)
        self.assertEqual(parsed.slice(parsed.blocks[0].content_span), "투자액은 -3억원이다.")
        self.assertEqual(parsed.slice(parsed.blocks[1].content_span), "-3억원은 음수다.")

    def test_ambiguous_numeric_bullet_is_not_guessed(self):
        parsed = self.parse("- 3억원\n+ 2억원\n")
        self.assertEqual([block.kind for block in parsed.blocks], [
            BlockKind.AMBIGUOUS_PREFIX, BlockKind.AMBIGUOUS_PREFIX,
        ])
        self.assertEqual(len(parsed.issues), 2)
        self.assertTrue(all(issue.code == "AMBIGUOUS_LINE_PREFIX" for issue in parsed.issues))

    def test_parenthesized_or_signed_numeric_blockquote_prefixes_remain_ambiguous(self):
        source = "> (3억원)\n> -3억원\n> -(3억원)\n> 약 3억원\n> - 투자액은 3억원이다.\n"
        parsed = self.parse(source)
        self.assertEqual([block.kind for block in parsed.blocks], [
            BlockKind.AMBIGUOUS_PREFIX, BlockKind.AMBIGUOUS_PREFIX,
            BlockKind.AMBIGUOUS_PREFIX, BlockKind.AMBIGUOUS_PREFIX,
            BlockKind.BLOCKQUOTE,
        ])

    def test_numeric_and_qualified_unordered_prefixes_remain_ambiguous(self):
        parsed = self.parse("- (3억원)\n- 약 3억원\n- 투자액은 3억원이다.\n")
        self.assertEqual([block.kind for block in parsed.blocks], [
            BlockKind.AMBIGUOUS_PREFIX, BlockKind.AMBIGUOUS_PREFIX, BlockKind.LIST_ITEM,
        ])

    def test_blockquote_and_numeric_comparator_are_separated_or_held(self):
        parsed = self.parse(">동부 공장은 63 MW이다.\n> 63 MW 비교 후보\n3억원 > 2억원이다.\n")
        self.assertEqual(parsed.blocks[0].kind, BlockKind.BLOCKQUOTE)
        self.assertEqual(parsed.blocks[1].kind, BlockKind.AMBIGUOUS_PREFIX)
        self.assertEqual(parsed.blocks[2].kind, BlockKind.PARAGRAPH)
        self.assertEqual(parsed.slice(parsed.blocks[0].lines[0].content_span), "동부 공장은 63 MW이다.")
        self.assertIn("AMBIGUOUS_LINE_PREFIX", [issue.code for issue in parsed.issues])

    def test_table_cells_have_exact_raw_and_trimmed_source_spans(self):
        source = "| 지표 | 값 |\n| --- | --- |\n| 매출 | 20억원 |\n"
        parsed = self.parse(source)
        table = parsed.blocks[0]
        self.assertEqual(table.kind, BlockKind.TABLE)
        self.assertEqual(len(table.cells), 6)
        values = [parsed.slice(cell.trimmed_span) for cell in table.cells if cell.trimmed_span]
        self.assertEqual(values, ["지표", "값", "---", "---", "매출", "20억원"])
        self.assertEqual(table.cells[-1].row_kind, "body")
        self.assertTrue(all(cell.span is not None for cell in table.cells))

    def test_escaped_and_code_span_pipes_do_not_split_table_cells(self):
        tick = chr(96)
        source = (
            "| 이름 | 설명 |\n"
            "| --- | --- |\n"
            + "| A | 값 \\| 추가 |\n"
            + "| B | " + tick + "x|y" + tick + " 코드 |\n"
        )
        parsed = self.parse(source)
        table = parsed.blocks[0]
        self.assertEqual(table.kind, BlockKind.TABLE)
        body_cells = [cell for cell in table.cells if cell.row_kind == "body"]
        self.assertEqual(len(body_cells), 4)
        self.assertIn("값 \\| 추가", parsed.slice(body_cells[1].span))
        self.assertIn("x|y", parsed.slice(body_cells[3].span))

    def test_backslash_does_not_escape_a_closing_backtick_inside_code_span(self):
        tick = chr(96)
        source = "| 이름 | 설명 | 추가 |\n| --- | --- | --- |\n| A | " + tick + "a" + chr(92) + tick + " | B |\n"
        parsed = self.parse(source)
        body = [cell for cell in parsed.blocks[0].cells if cell.row_kind == "body"]
        self.assertEqual(len(body), 3)
        self.assertIn(tick + "a" + chr(92) + tick, parsed.slice(body[1].span))

    def test_unmatched_backtick_does_not_swallow_table_delimiters(self):
        tick = chr(96)
        source = "| 이름 | 설명 | 추가 |\n| --- | --- | --- |\n| A | 닫히지 않은 " + tick + " 표시 | B |\n"
        parsed = self.parse(source)
        body = [cell for cell in parsed.blocks[0].cells if cell.row_kind == "body"]
        self.assertEqual(len(body), 3)

    def test_fenced_code_is_preserved_as_one_opaque_block(self):
        fence = chr(96) * 3
        source = "앞 문장\n" + fence + "python\n-3억원 > 2억원\n" + fence + "\n뒤 문장"
        parsed = self.parse(source)
        self.assertEqual([block.kind for block in parsed.blocks], [
            BlockKind.PARAGRAPH, BlockKind.FENCED_CODE, BlockKind.PARAGRAPH,
        ])
        code = parsed.blocks[1]
        self.assertEqual(parsed.slice(code.content_span), "-3억원 > 2억원\n")
        self.assertEqual(dict(code.attributes)["info"], "python")

    def test_unicode_offsets_are_code_points_not_utf8_byte_offsets(self):
        source = "효원🙂의 투자액은 3억원이다."
        parsed = self.parse(source)
        block = parsed.blocks[0]
        expected_start = source.index("투자액")
        span = block.content_span
        self.assertEqual(span.start, 0)
        self.assertEqual(parsed.slice(span), source)
        self.assertEqual(len(source), len(list(source)))
        self.assertGreater(len(source.encode("utf-8")), len(source))
        self.assertEqual(expected_start, 5)

    def test_original_bytes_hash_is_not_recomputed_from_normalized_text(self):
        source_bytes = b"\xef\xbb\xbfA\r\nB\r\n"
        parsed = parse_bytes(
            source_bytes,
            source_id="binary-source",
            version_id="raw-v1",
            language="und",
            encoding="utf-8",
        )
        self.assertEqual(parsed.source_sha256, sha256(source_bytes).hexdigest())
        self.assertEqual(parsed.source_text.encode("utf-8"), source_bytes)
        parsed.assert_lossless()

    def test_mismatched_original_bytes_are_rejected(self):
        with self.assertRaises(ValueError):
            parse_text(
                "A\n",
                source_id="s",
                version_id="v",
                original_bytes=b"B\n",
            )

    def test_unclosed_fence_is_reported_without_dropping_the_tail(self):
        fence = chr(96) * 3
        source = "앞 문장\n" + fence + "text\n내용\n"
        parsed = self.parse(source)
        self.assertEqual(parsed.blocks[-1].kind, BlockKind.FENCED_CODE)
        self.assertEqual(parsed.issues[0].code, "UNCLOSED_FENCE")
        parsed.assert_lossless()

    def test_empty_table_cells_keep_a_zero_width_source_offset(self):
        source = "| A || C |\n| --- | --- | --- |\n| x || z |\n"
        parsed = self.parse(source)
        table = parsed.blocks[0]
        empty = [cell for cell in table.cells if cell.span is None]
        self.assertEqual(len(empty), 2)
        self.assertTrue(all(cell.empty_at is not None for cell in empty))
        parsed.assert_lossless()

    def test_cr_only_line_endings_are_preserved(self):
        source = "첫 줄\r둘째 줄\r"
        parsed = self.parse(source)
        self.assertEqual(parsed.slice(parsed.blocks[0].span), source)
        self.assertEqual([line.ending for line in parsed.blocks[0].lines], ["\r", "\r"])
        parsed.assert_lossless()

    def test_empty_and_no_final_newline_documents_are_valid(self):
        empty = self.parse("")
        self.assertEqual(empty.blocks, ())
        empty.assert_lossless()
        plain = self.parse("끝 문장")
        self.assertEqual(plain.blocks[0].kind, BlockKind.PARAGRAPH)
        self.assertEqual(plain.slice(plain.blocks[0].span), "끝 문장")
        plain.assert_lossless()


if __name__ == "__main__":
    unittest.main()
