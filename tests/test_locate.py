"""Span localisation and overlap resolution — the part that keeps the HTML honest."""

from __future__ import annotations

import unittest

from _helpers import demo_annotations, demo_paper_text  # noqa: F401  (path bootstrap)

from paperlens.annotate import locate_span, resolve_overlaps
from paperlens.extract import extract_text
from paperlens.schema import Span

PARA = (
    "Retrieval augmentation is widely deployed on the assumption that grounding an answer "
    "in retrieved documents makes it less likely to be wrong. We test that assumption on "
    "long-form question answering, where answers span several paragraphs."
)


class ExactMatchTest(unittest.TestCase):
    def test_plain_substring(self):
        span = locate_span(PARA, "long-form question answering")
        self.assertIsNotNone(span)
        start, end = span
        self.assertEqual(PARA[start:end], "long-form question answering")

    def test_leading_and_trailing_punctuation_is_trimmed(self):
        start, end = locate_span(PARA, "  ,grounding an answer.")
        self.assertEqual(PARA[start:end], "grounding an answer")

    def test_quote_shorter_than_three_chars_is_rejected(self):
        self.assertIsNone(locate_span(PARA, "a"))
        self.assertIsNone(locate_span(PARA, "  "))

    def test_absent_quote_returns_none(self):
        self.assertIsNone(locate_span(PARA, "this sentence is not in the paragraph at all"))


class NormalisedMatchTest(unittest.TestCase):
    def test_curly_quotes_and_dashes_match_straight_ones(self):
        source = "The model's output \u2014 as we show \u2014 is anchored."
        span = locate_span(source, "The model's output - as we show - is anchored")
        self.assertIsNotNone(span)
        start, end = span
        # The trailing period is not part of the quote, so the highlight stops before it.
        self.assertEqual(source[start:end], "The model's output \u2014 as we show \u2014 is anchored")

    def test_case_differences_are_tolerated(self):
        source = "Retrieval Reduces unsupported claims by more than half."
        start, end = locate_span(source, "retrieval reduces unsupported claims")
        self.assertEqual(source[start:end], "Retrieval Reduces unsupported claims")

    def test_nbsp_and_extra_spaces_are_tolerated(self):
        source = "answers that cite a\u00a0real document for a claim"
        span = locate_span(source, "answers that cite a real document")
        self.assertIsNotNone(span)
        start, end = span
        self.assertTrue(source[start:end].startswith("answers that cite"))

    def test_offsets_point_back_into_the_original_text(self):
        source = "\u201cCitation error rises from 2.1% to 11.6%,\u201d they write."
        start, end = locate_span(source, '"Citation error rises from 2.1% to 11.6%"')
        # Punctuation the quote does not own (opening curly quote, comma) stays outside the mark.
        self.assertEqual(source[start:end], "Citation error rises from 2.1% to 11.6%")


class TruncatedMatchTest(unittest.TestCase):
    def test_mangled_tail_still_locates_the_head(self):
        source = "We argue that RAG relocates hallucination rather than removing it entirely."
        # The model appended words that are not in the source.
        start, end = locate_span(source, "We argue that RAG relocates hallucination rather than deleting")
        self.assertEqual(source[start:end], "We argue that RAG relocates hallucination rather than")

    def test_too_short_to_be_safe(self):
        self.assertIsNone(locate_span(PARA, "we replicate that finding on a second corpus of questions"))


class OverlapTest(unittest.TestCase):
    def test_contained_span_is_dropped(self):
        kept = resolve_overlaps(
            [
                Span("abc", "thesis", 0, 10),
                Span("abc", "term", 2, 6),
            ]
        )
        self.assertEqual(len(kept), 1)
        self.assertEqual((kept[0].start, kept[0].end), (0, 10))

    def test_partial_overlap_is_clipped(self):
        kept = resolve_overlaps(
            [
                Span("abc", "thesis", 0, 10),
                Span("abc", "evidence", 6, 20),
            ]
        )
        self.assertEqual(len(kept), 2)
        self.assertEqual((kept[1].start, kept[1].end), (10, 20))

    def test_sliver_after_clipping_is_dropped(self):
        kept = resolve_overlaps(
            [
                Span("abc", "thesis", 0, 10),
                Span("abc", "evidence", 9, 14),
            ]
        )
        self.assertEqual(len(kept), 1)

    def test_unlocated_spans_are_ignored(self):
        self.assertEqual(resolve_overlaps([Span("abc", "thesis")]), [])

    def test_result_is_sorted_and_non_overlapping(self):
        spans = [
            Span("abc", "thesis", 20, 30),
            Span("abc", "term", 0, 8),
            Span("abc", "evidence", 5, 22),
        ]
        kept = resolve_overlaps(spans)
        self.assertLessEqual([s.start for s in kept], [s.end for s in kept])
        for a, b in zip(kept, kept[1:]):
            self.assertLessEqual(a.end, b.start)


class FixtureLocationTest(unittest.TestCase):
    """Every quote shipped in the demo fixtures must locate at 100%."""

    def test_demo_spans_all_locate(self):
        data = demo_annotations()
        text = demo_paper_text()
        extracted = extract_text(text, source="demo_paper.md")
        found, total = 0, 0
        for para_raw in data["paragraphs"]:
            para = _find_para(extracted, para_raw["id"])
            self.assertIsNotNone(para, f"fixture paragraph {para_raw['id']} missing from demo_paper.md")
            for span in para_raw.get("spans", []):
                total += 1
                self.assertIsNotNone(
                    locate_span(para, span["text"]),
                    f"span not locatable in {para_raw['id']}: {span['text']!r}",
                )
                found += 1
        self.assertGreater(total, 20)
        self.assertEqual(found, total)


def _find_para(extracted, pid: str) -> str | None:
    index = 0
    for section in extracted.sections:
        for paragraph in section.paragraphs:
            index += 1
            if f"p{index:03d}" == pid:
                return paragraph
    return None


if __name__ == "__main__":
    unittest.main()
