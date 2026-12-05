"""Extraction from Markdown / plain text (PDF path is exercised only if PyMuPDF exists)."""

from __future__ import annotations

import pathlib
import tempfile
import unittest

from _helpers import demo_paper_text  # noqa: F401  (path bootstrap)

from paperlens.extract import extract_text, load

SAMPLE = """# A Study of Things

First paragraph of the preamble, long enough to survive the noise filter.

Second paragraph, also long enough to be kept around by the extractor.

## 1 Introduction

Intro paragraph one, which is comfortably longer than a heading.

Intro paragraph two, with a soft
line break that should be joined.

## 2 Method

We ran the experiment twice.
"""


class TextExtractionTest(unittest.TestCase):
    def test_sections_and_numbers_are_detected(self):
        result = extract_text(SAMPLE, source="inline.md")
        titles = [s.title for s in result.sections]
        self.assertIn("Introduction", titles)
        self.assertIn("Method", titles)
        numbers = {s.title: s.number for s in result.sections}
        self.assertEqual(numbers["Introduction"], "1")
        self.assertEqual(numbers["Method"], "2")

    def test_paragraphs_are_blank_line_separated(self):
        result = extract_text(SAMPLE, source="inline.md")
        intro = next(s for s in result.sections if s.title == "Introduction")
        self.assertEqual(len(intro.paragraphs), 2)

    def test_soft_line_breaks_are_joined(self):
        result = extract_text(SAMPLE, source="inline.md")
        intro = next(s for s in result.sections if s.title == "Introduction")
        self.assertIn("soft line break", intro.paragraphs[1])

    def test_paragraph_count_matches_sections(self):
        result = extract_text(SAMPLE, source="inline.md")
        self.assertEqual(result.paragraph_count, sum(len(s.paragraphs) for s in result.sections))

    def test_empty_input_raises(self):
        with self.assertRaises(RuntimeError):
            extract_text("   \n\n  \n")

    def test_demo_fixture_parses_into_ten_paragraphs(self):
        result = extract_text(demo_paper_text(), source="demo_paper.md")
        self.assertEqual(result.paragraph_count, 10)
        self.assertGreaterEqual(len(result.sections), 5)


class LoadTest(unittest.TestCase):
    def test_markdown_file_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "paper.md"
            path.write_text(SAMPLE, encoding="utf-8")
            result = load(path)
        self.assertEqual(result.source, "paper.md")
        self.assertGreater(result.paragraph_count, 2)

    def test_missing_file_raises_file_not_found(self):
        with self.assertRaises(FileNotFoundError):
            load("does/not/exist.md")

    def test_unsupported_suffix_raises_value_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "paper.docx"
            path.write_bytes(b"PK\x03\x04")
            with self.assertRaises(ValueError):
                load(path)


if __name__ == "__main__":
    unittest.main()
