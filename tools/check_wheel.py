#!/usr/bin/env python3
"""Verify that a built wheel actually ships the non-Python payload.

The report is one CSS file, one JS file and two JSON/markdown fixtures. They sit
inside the package, so hatchling should pick them up — but a packaging setting
that quietly drops templates only shows up at run time, in the user's terminal,
as `FileNotFoundError`. Checking the archive is cheap and catches it in CI.

    python tools/check_wheel.py
    python tools/check_wheel.py dist/paperlens-0.1.0-py3-none-any.whl
"""

from __future__ import annotations

import argparse
import glob
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

REQUIRED = [
    "paperlens/templates/report.css",
    "paperlens/templates/report.js",
    "paperlens/fixtures/demo_paper.md",
    "paperlens/fixtures/demo_annotations.json",
    "paperlens/__init__.py",
]


def find_wheel() -> Path:
    matches = sorted(glob.glob(str(ROOT / "dist" / "*.whl")))
    if not matches:
        sys.exit("no wheel in dist/ — run `python -m build` first")
    return Path(matches[-1])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("wheel", nargs="?", default=None)
    args = parser.parse_args(argv)

    wheel = Path(args.wheel) if args.wheel else find_wheel()
    with zipfile.ZipFile(wheel) as archive:
        names = set(archive.namelist())

    missing = [name for name in REQUIRED if name not in names]
    if missing:
        sys.exit(f"{wheel.name} is missing package data: {missing}")

    python_modules = sorted(n for n in names if n.endswith(".py") and "/" in n)
    print(f"  ok  {wheel.name}: {len(names)} entries, {len(python_modules)} modules, package data present")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
