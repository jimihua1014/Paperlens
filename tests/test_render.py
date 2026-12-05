"""HTML rendering: structure, escaping, highlight splicing, self-check."""

from __future__ import annotations

import re
import unittest

from _helpers import demo_annotations, demo_paper_text  # noqa: F401  (path bootstrap)

from paperlens.annotate import annotate, AnnotateOptions
from paperlens.extract import extract_text
from paperlens.render import check_html, esc, render, render_english
from paperlens.schema import Note, Paragraph, Report, ReportMeta, Section, Span


def build_demo() -> Report:
    extracted = extract_text(demo_paper_text(), source="demo_paper.md")
    return annotate(extracted, None, AnnotateOptions(verbose=False), demo_data=demo_annotations())


class EscapeTest(unittest.TestCase):
    def test_markup_is_neutralised(self):
        self.assertEqual(esc("<script>alert(1)</script>"), "&lt;script&gt;alert(1)&lt;/script&gt;")

    def test_ampersand_and_quotes(self):
        self.assertEqual(esc('a & b "c"'), 'a &amp; b "c"')


class HighlightTest(unittest.TestCase):
    def test_marks_are_spliced_at_the_located_offsets(self):
        para = Paragraph(
            id="p001",
            section="s1",
            en="Alpha beta gamma.",
            spans=[Span("beta gamma", "evidence", 6, 16)],
        )
        para.spans[0].start, para.spans[0].end = 6, 16
        html = render_english(para)
        self.assertIn('<mark class="hl" data-dim="evidence"', html)
        self.assertIn(">beta gamma</mark>", html)
        self.assertTrue(html.startswith("Alpha "))

    def test_unlocated_spans_are_simply_not_rendered(self):
        para = Paragraph(id="p001", section="s1", en="Alpha beta.", spans=[Span("beta", "term")])
        self.assertNotIn("<mark", render_english(para))

    def test_text_is_escaped_around_the_marks(self):
        para = Paragraph(id="p001", section="s1", en="a < b and c.", spans=[])
        self.assertIn("a &lt; b and c.", render_english(para))


class FullRenderTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = build_demo()
        cls.html = render(cls.report)

    def test_self_check_is_clean(self):
        self.assertEqual(check_html(self.html), [])

    def test_required_blocks_are_present(self):
        for needle in (
            'class="masthead"',
            'class="legend"',
            'class="section-nav"',
            'class="paper-grid"',
            'class="note"',
            'class="zh"',
            'class="outline"',
            'class="report-footer"',
        ):
            self.assertIn(needle, self.html, needle)

    def test_five_legend_chips_with_counts(self):
        chips = re.findall(r'<button class="chip" data-dim="([a-z]+)"', self.html)
        self.assertEqual(chips, ["thesis", "term", "evidence", "concession", "method"])

    def test_every_paragraph_has_a_matching_note(self):
        pids = re.findall(r'<article class="para" data-pid="([^"]+)"', self.html)
        nids = re.findall(r'<aside class="note"[^>]*data-pid="([^"]+)"', self.html)
        self.assertEqual(pids, nids)
        self.assertEqual(len(pids), 10)

    def test_section_anchors_match_nav_links(self):
        anchors = re.findall(r'<header class="section-head" id="([^"]+)"', self.html)
        links = re.findall(r'<a href="#([^"]+)" data-target=', self.html)
        self.assertEqual(anchors, links)

    def test_locate_rate_is_reported_in_the_masthead(self):
        self.assertIn("100%", self.html)

    def test_no_placeholder_survives(self):
        for token in ("{title}", "{css}", "{js}", "{body}", "{legend}"):
            self.assertNotIn(token, self.html)

    def test_check_html_catches_a_broken_document(self):
        problems = check_html("<html><body><div class='paper-grid'><main>")
        self.assertTrue(any("Unclosed" in p for p in problems))

    def test_check_html_flags_a_missing_grid(self):
        problems = check_html("<html><body><main><mark class=\"hl\"></mark></main></body></html>")
        self.assertTrue(any("paper-grid" in p for p in problems))


class DegradedInputTest(unittest.TestCase):
    """A hand-built report with no outline and no spans must still render."""

    def test_minimal_report_renders_and_self_checks(self):
        report = Report(
            meta=ReportMeta(title="Bare <paper>"),
            sections=[
                Section(
                    id="s1",
                    number="1",
                    title="Intro",
                    paragraphs=[Paragraph(id="p001", section="s1", en="Only one sentence.", zh="只有一句。")],
                )
            ],
        )
        html = render(report)
        self.assertEqual(check_html(html), [])
        self.assertIn("Bare &lt;paper&gt;", html)
        self.assertNotIn('<section class="outline"', html)

    def test_note_colour_comes_from_the_function(self):
        report = Report(
            sections=[
                Section(
                    id="s1",
                    number="",
                    title="T",
                    paragraphs=[
                        Paragraph(
                            id="p001",
                            section="s1",
                            en="Evidence here.",
                            note=Note(function="Providing evidence", role="r", techniques=["t"]),
                        )
                    ],
                )
            ]
        )
        self.assertIn('data-color="blue"', render(report))


if __name__ == "__main__":
    unittest.main()
