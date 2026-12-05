"""Data model: JSON round-trip, normalisation, derived statistics."""

from __future__ import annotations

import unittest

from _helpers import demo_annotations, demo_paper_text  # noqa: F401  (path bootstrap)

from paperlens.schema import (
    ARGUMENT_STAGES,
    DIMENSION_ORDER,
    DIMENSIONS,
    FUNCTION_COLOR,
    PARAGRAPH_FUNCTIONS,
    Note,
    Outline,
    OutlineStage,
    Report,
    Span,
    content_hash,
)


class DimensionTest(unittest.TestCase):
    def test_every_dimension_has_a_colour_and_both_labels(self):
        for key, meta in DIMENSIONS.items():
            self.assertIn("color", meta, key)
            self.assertTrue(meta["label_en"], key)
            self.assertTrue(meta["label_zh"], key)

    def test_order_matches_the_dict(self):
        self.assertEqual(set(DIMENSION_ORDER), set(DIMENSIONS))

    def test_every_paragraph_function_has_a_colour_and_a_chinese_label(self):
        for function in PARAGRAPH_FUNCTIONS:
            self.assertIn(function, FUNCTION_COLOR)
            note = Note(function=function)
            self.assertTrue(note.function_zh)
            # The Chinese label must actually be a translation, not the raw id.
            self.assertNotEqual(note.function_zh, function)


class NoteNormalisationTest(unittest.TestCase):
    def test_unknown_function_falls_back_instead_of_inventing_a_label(self):
        note = Note(function="Being smug").normalized()
        self.assertEqual(note.function, "Transition")

    def test_empty_role_and_techniques_get_defaults(self):
        note = Note(function="Providing evidence", role="  ", techniques=["", "   "]).normalized()
        self.assertTrue(note.role)
        self.assertEqual(len(note.techniques), 1)

    def test_whitespace_is_collapsed(self):
        note = Note(function="Rebuttal", role="a   b\n\nc", techniques=["x  y"]).normalized()
        self.assertEqual(note.role, "a b c")
        self.assertEqual(note.techniques, ["x y"])


class OutlineNormalisationTest(unittest.TestCase):
    def test_stages_are_deduplicated_and_sorted(self):
        outline = Outline(
            skeleton=[
                OutlineStage("Conclusion", "c"),
                OutlineStage("Question", "q"),
                OutlineStage("Question", "q again"),
                OutlineStage("Not a stage", "nope"),
            ]
        ).normalized()
        self.assertEqual([s.stage for s in outline.skeleton], ["Question", "Conclusion"])
        self.assertEqual(outline.skeleton[0].text, "q")

    def test_chinese_stage_labels(self):
        stage = OutlineStage("Rebuttal", "x")
        self.assertEqual(stage.stage_zh, "反驳")

    def test_all_stages_round_trip(self):
        outline = Outline(skeleton=[OutlineStage(s, s.lower()) for s in ARGUMENT_STAGES]).normalized()
        self.assertEqual([s.stage for s in outline.skeleton], list(ARGUMENT_STAGES))


class SpanTest(unittest.TestCase):
    def test_located_requires_a_real_interval(self):
        self.assertFalse(Span("x", "thesis").located)
        self.assertFalse(Span("x", "thesis", start=3, end=3).located)
        self.assertTrue(Span("x", "thesis", start=3, end=4).located)

    def test_unknown_type_still_gets_a_colour(self):
        self.assertTrue(Span("x", "wat").color)


class ReportRoundTripTest(unittest.TestCase):
    def test_to_dict_from_dict_preserves_content(self):
        report = Report.from_dict(_toy_report_dict())
        again = Report.from_dict(report.to_dict())
        self.assertEqual(again.meta.title, report.meta.title)
        self.assertEqual(len(again.paragraphs), len(report.paragraphs))
        for a, b in zip(again.paragraphs, report.paragraphs):
            self.assertEqual(a.en, b.en)
            self.assertEqual(a.zh, b.zh)
            self.assertEqual([s.type for s in a.spans], [s.type for s in b.spans])
            self.assertEqual(a.note.function, b.note.function)

    def test_stats_are_derived_not_stored(self):
        report = Report.from_dict(_toy_report_dict())
        stats = report.stats()
        self.assertEqual(stats["paragraphs"], 2)
        self.assertEqual(stats["sections"], 1)
        self.assertEqual(stats["spans"], 3)
        self.assertEqual(stats["dimensions"]["thesis"], 2)
        self.assertEqual(stats["words"], len("Alpha beta gamma. Delta epsilon.".split()))

    def test_meta_tolerates_unknown_keys(self):
        data = _toy_report_dict()
        data["meta"]["this_key_does_not_exist"] = 1
        report = Report.from_dict(data)
        self.assertEqual(report.meta.title, "A toy paper")

    def test_missing_spans_and_notes_do_not_crash(self):
        report = Report.from_dict({"meta": {"title": "T"}, "sections": [{"paragraphs": [{"en": "hello"}]}]})
        self.assertEqual(len(report.paragraphs), 1)
        self.assertEqual(report.paragraphs[0].note.function, "Transition")


class HashTest(unittest.TestCase):
    def test_hash_is_stable_and_sensitive_to_input(self):
        self.assertEqual(content_hash("a", "b"), content_hash("a", "b"))
        self.assertNotEqual(content_hash("a", "b"), content_hash("a", "c"))
        # A separator is included, so the pair ("ab","") must not collide with ("a","b").
        self.assertNotEqual(content_hash("ab", ""), content_hash("a", "b"))


def _toy_report_dict() -> dict:
    return {
        "meta": {"title": "A toy paper", "authors": "A. Author", "venue": "Toy Conf"},
        "sections": [
            {
                "id": "s1",
                "number": "1",
                "title": "Introduction",
                "paragraphs": [
                    {
                        "id": "p001",
                        "en": "Alpha beta gamma.",
                        "zh": "阿尔法贝塔伽马。",
                        "spans": [
                            {"text": "Alpha beta", "type": "thesis"},
                            {"text": "gamma", "type": "term"},
                        ],
                        "note": {
                            "function": "Stating the thesis",
                            "role": "States the claim.",
                            "techniques": ["parallelism"],
                        },
                    },
                    {
                        "id": "p002",
                        "en": "Delta epsilon.",
                        "zh": "德尔塔艾普西龙。",
                        "spans": [{"text": "Delta", "type": "thesis"}],
                        "note": {"function": "Providing evidence", "role": "Gives numbers."},
                    },
                ],
            }
        ],
        "outline": {
            "skeleton": [
                {"stage": "Question", "text": "Does it work?"},
                {"stage": "Thesis", "text": "Yes, partly."},
            ],
            "thesis": "It works, partly.",
            "strongest": "The ablation.",
            "weakest": "One dataset.",
        },
    }


if __name__ == "__main__":
    unittest.main()
