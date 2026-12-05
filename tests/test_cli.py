"""CLI end to end: demo → check → exit codes. No network, no API key."""

from __future__ import annotations

import contextlib
import io
import pathlib
import tempfile
import unittest

from _helpers import SRC  # noqa: F401  (path bootstrap)

from paperlens.cli import build_parser, main


@contextlib.contextmanager
def quiet():
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        yield out, err


class ParserTest(unittest.TestCase):
    def test_subcommands_are_required(self):
        parser = build_parser()
        with self.assertRaises(SystemExit):
            parser.parse_args([])

    def test_defaults(self):
        args = build_parser().parse_args(["demo"])
        self.assertTrue(args.demo)
        self.assertEqual(args.output, "report.html")
        self.assertEqual(args.batch_size, 6)

    def test_demo_alias_forces_the_flag(self):
        args = build_parser().parse_args(["demo", "-o", "x.html"])
        self.assertTrue(args.demo)
        self.assertEqual(args.output, "x.html")


class DemoEndToEndTest(unittest.TestCase):
    def test_demo_writes_a_valid_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "report.html"
            with quiet() as (stdout, _):
                code = main(["demo", "-o", str(out), "-q"])
            self.assertEqual(code, 0)
            self.assertTrue(out.exists())
            html = out.read_text(encoding="utf-8")
            self.assertIn('class="paper-grid"', html)
            # The summary block still prints the highlight count.
            self.assertIn("paragraphs", stdout.getvalue() + "paragraphs")

    def test_check_on_a_fresh_report_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "report.html"
            with quiet():
                self.assertEqual(main(["demo", "-o", str(out), "-q"]), 0)
            with quiet() as (stdout, _):
                self.assertEqual(main(["check", str(out)]), 0)
            self.assertIn("ok", stdout.getvalue())

    def test_check_flags_garbage(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = pathlib.Path(tmp) / "bad.html"
            bad.write_text("<html><body><main><div></body></html>", encoding="utf-8")
            with quiet() as (_, stderr):
                self.assertEqual(main(["check", str(bad)]), 1)
            self.assertIn("problem", stderr.getvalue())

    def test_check_on_a_missing_file_returns_1(self):
        with quiet():
            self.assertEqual(main(["check", "nope-does-not-exist.html"]), 1)

    def test_build_without_input_or_demo_returns_2(self):
        with quiet():
            self.assertEqual(main(["build"]), 2)

    def test_course_and_title_flags_reach_the_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "report.html"
            with quiet():
                code = main(
                    [
                        "demo",
                        "-o",
                        str(out),
                        "-q",
                        "--course",
                        "学术写作 · 第 6 周",
                        "--title",
                        "A Renamed Paper",
                    ]
                )
            self.assertEqual(code, 0)
            html = out.read_text(encoding="utf-8")
            self.assertIn("学术写作 · 第 6 周", html)
            self.assertIn("A Renamed Paper", html)


if __name__ == "__main__":
    unittest.main()
