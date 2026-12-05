"""Turn a PDF (or plain text) into a flat list of sections and paragraphs.

The output of this module is the only thing the annotator ever sees, so the
quality bar here is "readable, correctly ordered prose" — not pixel-perfect
layout recovery. Two-column PDFs are handled by clustering blocks per page into
a left and a right column and reading each column top-to-bottom.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

# ---------------------------------------------------------------------------
# Section heading detection
# ---------------------------------------------------------------------------
_HEADING_WORDS = (
    "abstract|introduction|related work|background|literature review|"
    "method|methods|methodology|approach|model|system design|"
    "experimental setup|experiments|experiment|evaluation|"
    "results|result|findings|analysis|ablation|"
    "discussion|limitations|threats to validity|"
    "conclusion|conclusions|future work|"
    "references|bibliography|appendix|acknowledgements|acknowledgments"
)

# "3 Method", "3.2 Experimental Setup", "IV. RESULTS", "Abstract", "## Introduction"
_HEADING_RE = re.compile(
    r"^\s*(?:#{1,4}\s*)?"
    r"(?:(?P<num>(?:\d{1,2}(?:\.\d{1,2}){0,2})|[IVX]{1,4})[.)]?\s+)?"
    r"(?P<title>" + _HEADING_WORDS + r")\s*[:.]?\s*$",
    re.IGNORECASE,
)

_CAPTION_RE = re.compile(
    r"^\s*(?:figure|fig\.?|table|algorithm|eq\.?|equation)\s*\d+", re.IGNORECASE
)
_SENTENCE_END = re.compile(r"[.!?:;\"'”’)\]]\s*$")


@dataclass
class RawSection:
    number: str
    title: str
    paragraphs: list[str] = field(default_factory=list)


@dataclass
class ExtractResult:
    title: str = ""
    authors: str = ""
    source: str = ""
    sections: list[RawSection] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def paragraph_count(self) -> int:
        return sum(len(s.paragraphs) for s in self.sections)


# ---------------------------------------------------------------------------
# Text normalisation
# ---------------------------------------------------------------------------
def _clean_block(text: str) -> str:
    text = text.replace("\u00ad", "")
    # de-hyphenate words split across lines: "hyphen-\nation" -> "hyphenation"
    text = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", text)
    text = re.sub(r"\s*\n\s*", " ", text)
    text = text.replace("\u2019", "'").replace("\u201c", '"').replace("\u201d", '"')
    text = re.sub(r"(?<=\w)\s{2,}(?=\w)", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _looks_like_heading(line: str) -> re.Match[str] | None:
    if len(line) > 90:
        return None
    return _HEADING_RE.match(line)


def _is_noise(text: str) -> bool:
    if len(text) < 25:
        return True
    if _CAPTION_RE.match(text):
        return True
    # page numbers, running heads, arXiv stamps
    if re.fullmatch(r"[\d\s\-–—./]+", text):
        return True
    if re.match(r"^(arxiv|preprint|under review|published as|proceedings of)", text, re.I) and len(text) < 160:
        return True
    letters = sum(ch.isalpha() for ch in text)
    return letters / max(len(text), 1) < 0.45


# ---------------------------------------------------------------------------
# PDF path
# ---------------------------------------------------------------------------
def _page_blocks(page) -> list[tuple[float, float, float, float, str]]:
    blocks = []
    for block in page.get_text("blocks"):
        x0, y0, x1, y1, text = block[0], block[1], block[2], block[3], block[4]
        cleaned = _clean_block(text)
        if cleaned:
            blocks.append((x0, y0, x1, y1, cleaned))
    return blocks


def _detect_columns(blocks, page_width: float) -> int:
    """Guess 1 vs 2 columns from the width distribution of text blocks."""
    if len(blocks) < 6:
        return 1
    narrow = sum(1 for b in blocks if (b[2] - b[0]) < page_width * 0.58)
    return 2 if narrow / len(blocks) > 0.55 else 1


def _strip_running_heads(pages: list[list[tuple]], page_height: float) -> None:
    """Remove blocks that repeat in the top/bottom margin across pages."""
    counter: Counter[str] = Counter()
    for blocks in pages:
        for x0, y0, x1, y1, text in blocks:
            if y0 < page_height * 0.07 or y1 > page_height * 0.93:
                counter[text] += 1
    repeated = {t for t, c in counter.items() if c >= 2 and len(t) < 120}
    if not repeated:
        return
    for blocks in pages:
        blocks[:] = [b for b in blocks if b[4] not in repeated]


def extract_pdf(path: Path) -> ExtractResult:
    try:
        import pymupdf  # type: ignore
    except ImportError:  # pragma: no cover - exercised only without the extra
        try:
            import fitz as pymupdf  # type: ignore
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError(
                "PDF input needs PyMuPDF. Install it with: pip install 'paperlens[pdf]'"
            ) from exc

    result = ExtractResult(source=path.name)
    doc = pymupdf.open(str(path))
    try:
        pages: list[list[tuple]] = []
        for page in doc:
            pages.append(_page_blocks(page))
        if pages:
            _strip_running_heads(pages, doc[0].rect.height)

        ordered: list[tuple[str, bool]] = []
        for page, blocks in zip(doc, pages):
            if not blocks:
                continue
            mid = page.rect.width / 2
            cols = _detect_columns(blocks, page.rect.width)
            if cols == 2:
                blocks.sort(key=lambda b: (0 if (b[0] + b[2]) / 2 < mid else 1, b[1]))
            else:
                blocks.sort(key=lambda b: b[1])
            for b in blocks:
                ordered.append((b[4], cols == 2))

        # First real line is usually the title; short + no terminal period.
        if ordered:
            first = ordered[0][0]
            if len(first) < 240 and not first.endswith("."):
                result.title = first
                ordered = ordered[1:]
                if ordered:
                    author_line = ordered[0][0]
                    if 3 < len(author_line) < 240 and not _looks_like_heading(author_line):
                        result.authors = author_line
                        ordered = ordered[1:]

        sections = _group_into_sections([t for t, _ in ordered])
    finally:
        doc.close()

    if not sections:
        raise RuntimeError(f"No text extracted from {path.name} (scanned PDF? try OCR first).")
    result.sections = sections
    if result.paragraph_count < 3:
        result.warnings.append("Very few paragraphs detected — the PDF may be image-based or heavily formatted.")
    return result


def _group_into_sections(texts: list[str]) -> list[RawSection]:
    sections: list[RawSection] = []
    current = RawSection(number="", title="Preamble")
    buffer: list[str] = []

    def flush() -> None:
        nonlocal buffer
        if buffer:
            current.paragraphs.append(_merge(buffer))
            buffer = []

    for text in texts:
        match = _looks_like_heading(text)
        if match:
            flush()
            if current.paragraphs or current.title == "Preamble":
                sections.append(current)
            title = text.strip("# ").strip()
            current = RawSection(number=(match.group("num") or "").strip(), title=title)
            continue
        if _is_noise(text):
            continue
        if _CAPTION_RE.match(text):
            continue
        if buffer and not _SENTENCE_END.search(buffer[-1]) and len(buffer[-1]) < 200:
            buffer.append(text)
        else:
            flush()
            buffer = [text]
    flush()
    if current.paragraphs:
        sections.append(current)

    # Drop trailing bibliography / appendix noise.
    cut = len(sections)
    for i, sec in enumerate(sections):
        if re.match(r"^(references|bibliography|appendix|acknowledg)", sec.title, re.I):
            cut = i
            break
    sections = sections[:cut]
    return [s for s in sections if s.paragraphs]


def _merge(parts: list[str]) -> str:
    out = parts[0]
    for nxt in parts[1:]:
        if out.endswith("-"):
            out = out[:-1] + nxt
        else:
            out = f"{out} {nxt}"
    return _clean_block(out)


# ---------------------------------------------------------------------------
# Plain-text path (also used by the demo fixtures and by tests)
# ---------------------------------------------------------------------------
def extract_text(text: str, source: str = "inline") -> ExtractResult:
    result = ExtractResult(source=source)
    sections: list[RawSection] = []
    current = RawSection(number="", title="Preamble")
    buffer: list[str] = []

    def flush() -> None:
        nonlocal buffer
        if buffer:
            joined = _clean_block(" ".join(buffer))
            if joined:
                current.paragraphs.append(joined)
            buffer = []

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            flush()
            continue
        if line.startswith("#"):
            flush()
            if current.paragraphs:
                sections.append(current)
            title = line.lstrip("#").strip()
            num = ""
            m = re.match(r"^(\d+(?:\.\d+)*)[.)]?\s+(.*)$", title)
            if m:
                num, title = m.group(1), m.group(2)
            current = RawSection(number=num, title=title)
            continue
        buffer.append(line)
    flush()
    if current.paragraphs:
        sections.append(current)

    if not sections:
        raise RuntimeError("No paragraphs found in input text.")
    result.sections = sections
    if len(sections[0].paragraphs) and len(sections[0].title) < 5:
        result.title = sections[0].title
    return result


def load(path: str | Path) -> ExtractResult:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Input not found: {p}")
    if p.suffix.lower() == ".pdf":
        return extract_pdf(p)
    if p.suffix.lower() in {".txt", ".md", ".markdown", ".text"}:
        return extract_text(p.read_text(encoding="utf-8", errors="replace"), source=p.name)
    raise ValueError(f"Unsupported input type: {p.suffix} (expected .pdf, .txt or .md)")
