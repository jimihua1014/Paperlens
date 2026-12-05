#!/usr/bin/env python3
"""Compare a freshly built demo against the committed one.

`examples/demo-report.html` is checked in so visitors can open the output
without running anything, which means it can silently drift away from what the
renderer actually produces. This script compares everything after `<main>` (the
masthead carries a build timestamp that differs by design).

    python tools/check_drift.py                     # warn only, always exits 0
    python tools/check_drift.py --strict            # exit 1 on drift
    python tools/check_drift.py --fresh build/x.html --committed examples/demo-report.html

Wire the warning form into CI so a contributor sees it without being blocked;
use --strict before publishing a release.
"""

from __future__ import annotations

import argparse
import difflib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_FRESH = ROOT / "build" / "demo-report.html"
DEFAULT_COMMITTED = ROOT / "examples" / "demo-report.html"


def body(text: str) -> str:
    """Everything from <main> onward — skips the timestamped masthead."""
    marker = "<main>"
    head, sep, tail = text.partition(marker)
    return sep + tail if sep else text


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--fresh", default=str(DEFAULT_FRESH))
    parser.add_argument("--committed", default=str(DEFAULT_COMMITTED))
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--context", type=int, default=3)
    args = parser.parse_args(argv)

    fresh_path, committed_path = Path(args.fresh), Path(args.committed)
    for path in (fresh_path, committed_path):
        if not path.exists():
            sys.exit(f"missing {path}")

    fresh = body(fresh_path.read_text(encoding="utf-8"))
    committed = body(committed_path.read_text(encoding="utf-8"))

    if fresh == committed:
        print(f"  ok  {committed_path.name} matches a fresh build")
        return 0

    diff = list(
        difflib.unified_diff(
            committed.splitlines(),
            fresh.splitlines(),
            fromfile=f"committed/{committed_path.name}",
            tofile=f"fresh/{fresh_path.name}",
            n=args.context,
            lineterm="",
        )
    )
    print("\n".join(diff[:120]), file=sys.stderr)
    if len(diff) > 120:
        print(f"... {len(diff) - 120} more diff lines", file=sys.stderr)

    message = "examples/demo-report.html is stale — run `make demo` and commit the result."
    if args.strict:
        sys.exit(message)
    print(f"::warning::{message}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
