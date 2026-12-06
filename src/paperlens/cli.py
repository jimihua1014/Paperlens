"""Command line interface: `paperlens build`, `paperlens demo`, `paperlens check`."""

from __future__ import annotations

import argparse
import json
import sys
import time
import webbrowser
from pathlib import Path

from . import __version__
from .annotate import AnnotateOptions, annotate
from .extract import extract_text, load as load_source
from .llm import LLMClient, LLMError, resolve_provider
from .render import audit, check_html, render, write
from .schema import Report

FIXTURES = Path(__file__).parent / "fixtures"
BANNER = "PaperLens · bilingual close-reading reports for papers"


def _load_demo() -> tuple:
    text = (FIXTURES / "demo_paper.md").read_text(encoding="utf-8")
    data = json.loads((FIXTURES / "demo_annotations.json").read_text(encoding="utf-8"))
    return extract_text(text, source="demo_paper.md"), data


def _summarize(report: Report, elapsed: float, output: Path, client: LLMClient | None) -> None:
    stats = report.stats()
    print()
    print(f"  output      {output}")
    print(f"  paragraphs  {stats['paragraphs']} in {stats['sections']} sections")
    print(f"  highlights  {stats['spans']} ({stats['locate_rate']:.0%} located verbatim)")
    for key, count in stats["dimensions"].items():
        print(f"    - {key:<11} {count}")
    if client is not None and client.calls:
        print(f"  model       {client.provider.name}/{client.provider.model}")
        print(f"  calls       {client.calls}  tokens in/out: {client.prompt_tokens}/{client.completion_tokens}")
    print(f"  elapsed     {elapsed:.1f}s")
    if report.warnings:
        print(f"  warnings    {len(report.warnings)} (see the report footer)")
    print()


def cmd_build(args: argparse.Namespace) -> int:
    started = time.time()
    output = Path(args.output)

    if args.demo:
        extracted, data = _load_demo()
        if args.input:
            print(f"  note: --demo ignores the input file ({args.input}).")
        report = annotate(
            extracted,
            None,
            AnnotateOptions(
                courses=args.course,
                cache_dir=args.cache_dir,
                use_cache=not args.no_cache,
                verbose=not args.quiet,
            ),
            demo_data=data,
        )
        report.meta.course = args.course or report.meta.course
        client = None
    else:
        if not args.input:
            print("error: an input file is required (or pass --demo).", file=sys.stderr)
            return 2
        print(f"  reading     {args.input}")
        extracted = load_source(args.input)
        print(f"  extracted   {extracted.paragraph_count} paragraphs / {len(extracted.sections)} sections")

        provider = resolve_provider(args.provider, args.model, args.base_url, args.api_key)
        client = LLMClient(provider)
        print(f"  provider    {provider.name} · {provider.model}")
        options = AnnotateOptions(
            batch_size=args.batch_size,
            cache_dir=args.cache_dir,
            use_cache=not args.no_cache,
            courses=args.course,
            verbose=not args.quiet,
        )
        try:
            report = annotate(extracted, client, options)
        except LLMError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        report.meta.model = f"{provider.name}/{provider.model}"

    report.meta.course = args.course or report.meta.course
    if args.title:
        report.meta.title = args.title

    html = render(report)
    problems = check_html(html)
    notes = audit(report)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(html, encoding="utf-8")
    if problems:
        print(f"  self-check  {len(problems)} issue(s):", file=sys.stderr)
        for p in problems:
            print(f"    - {p}", file=sys.stderr)
    if notes:
        print(f"  audit       {len(notes)} note(s):", file=sys.stderr)
        for n in notes:
            print(f"    - {n}", file=sys.stderr)

    _summarize(report, time.time() - started, output, client)

    if args.open:
        webbrowser.open(output.resolve().as_uri())
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    path = Path(args.file)
    if not path.exists():
        print(f"error: {path} not found", file=sys.stderr)
        return 1
    problems = check_html(path.read_text(encoding="utf-8"))
    if not problems:
        print(f"  ok  {path} ({path.stat().st_size / 1024:.0f} KB, structure valid)")
        return 0
    print(f"  {len(problems)} problem(s) in {path}:", file=sys.stderr)
    for p in problems:
        print(f"    - {p}", file=sys.stderr)
    return 1


def cmd_demo(args: argparse.Namespace) -> int:
    args.demo = True
    return cmd_build(args)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="paperlens",
        description=BANNER,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "examples:\n"
            "  paperlens demo                       # offline demo, no API key\n"
            "  paperlens build paper.pdf            # needs an API key\n"
            "  paperlens build paper.pdf --provider ollama --model qwen2.5:14b-instruct\n"
            "  paperlens check report.html\n"
        ),
    )
    parser.add_argument("--version", action="version", version=f"paperlens {__version__}")

    sub = parser.add_subparsers(dest="command")
    sub.required = True

    def add_build_flags(p: argparse.ArgumentParser) -> None:
        p.add_argument("input", nargs="?", help="paper file (.pdf / .txt / .md)")
        p.add_argument("-o", "--output", default="report.html", help="output HTML path (default: report.html)")
        p.add_argument("--provider", help="deepseek | openai | moonshot | zhipu | ollama | lmstudio")
        p.add_argument("--model", help="model id, e.g. deepseek-chat")
        p.add_argument("--base-url", help="custom OpenAI-compatible base URL (…/v1)")
        p.add_argument("--api-key", help="API key (prefer PAPERLENS_API_KEY)")
        p.add_argument("--course", default="", help="course label shown in the masthead")
        p.add_argument("--title", default="", help="override the detected paper title")
        p.add_argument("--batch-size", type=int, default=6, help="paragraphs per request (default 6)")
        p.add_argument("--cache-dir", type=Path, help="annotation cache directory")
        p.add_argument("--no-cache", action="store_true", help="disable the on-disk cache")
        p.add_argument("--demo", action="store_true", help="render the bundled example, no API key")
        p.add_argument("--open", action="store_true", help="open the result in a browser")
        p.add_argument("-q", "--quiet", action="store_true")

    build = sub.add_parser("build", help="annotate a paper and render the HTML report")
    add_build_flags(build)
    build.set_defaults(func=cmd_build)

    demo = sub.add_parser("demo", help="alias for `build --demo`")
    add_build_flags(demo)
    demo.set_defaults(func=cmd_demo, demo=True)

    check = sub.add_parser("check", help="validate a generated report")
    check.add_argument("file")
    check.set_defaults(func=cmd_check)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except KeyboardInterrupt:
        print("\n  interrupted", file=sys.stderr)
        return 130
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
