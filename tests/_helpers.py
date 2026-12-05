"""Shared helpers for the test suite (stdlib only)."""

from __future__ import annotations

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
FIXTURES = SRC / "paperlens" / "fixtures"

if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


def demo_paper_text() -> str:
    return (FIXTURES / "demo_paper.md").read_text(encoding="utf-8")


def demo_annotations() -> dict:
    return json.loads((FIXTURES / "demo_annotations.json").read_text(encoding="utf-8"))
