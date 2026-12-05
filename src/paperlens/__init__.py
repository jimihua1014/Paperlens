"""PaperLens — turn a paper into a bilingual, annotated close-reading report."""

from __future__ import annotations

__version__ = "0.1.0"
__all__ = ["__version__", "annotate", "render", "Report"]

from .schema import Report  # noqa: E402
from .annotate import annotate  # noqa: E402
from .render import render, write  # noqa: E402
