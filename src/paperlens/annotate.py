"""Annotate extracted paragraphs: translate, tag spans, write the margin notes.

The pipeline is deliberately boring: batch the paragraphs, ask the model for
strict JSON, then *locate* every quoted span mechanically. We never trust the
model's character offsets — quoting plus localisation removes a whole class of
silent corruption.
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence

from .extract import ExtractResult, RawSection
from .llm import LLMClient, LLMError, parse_json_loose
from .schema import (
    DIMENSION_ORDER,
    DIMENSIONS,
    PARAGRAPH_FUNCTIONS,
    Paragraph,
    Report,
    ReportMeta,
    Section,
    Span,
    Note,
    Outline,
    OutlineStage,
    content_hash,
)

MAX_PARAGRAPHS_PER_BATCH = 6
MAX_WORDS_PER_BATCH = 2600

# ---------------------------------------------------------------------------
# Prompts
# ---------------------------------------------------------------------------
SYSTEM_PROMPT = """You are a senior academic editor who prepares close-reading \
materials for a graduate research seminar. You have two skills: you translate \
English academic prose into idiomatic Chinese, and you dissect how an argument \
is actually built — which sentence carries the thesis, where the evidence sits, \
how objections are handled, and where the reasoning is thin.

You always answer with a single JSON object and nothing else. No markdown, no \
commentary, no code fences."""

DIMENSION_SPEC = "\n".join(
    f"- {key}: {meta['label_en']}" for key, meta in DIMENSIONS.items()
)

BATCH_PROMPT = """Annotate the paragraphs below from one academic paper.

Return exactly this JSON shape:

{{
  "paragraphs": [
    {{
      "id": "<paragraph id, echoed back verbatim>",
      "zh": "<Chinese translation>",
      "spans": [{{"text": "<verbatim quote from the English>", "type": "<dimension>"}}],
      "note": {{
        "function": "<one value from the function list>",
        "role": "<one Chinese sentence: this paragraph's job in the overall argument chain>",
        "techniques": ["<Chinese: a rhetorical/argumentative move worth noticing, or a potential weakness>"],
        "verdict": "<optional: 论证强度 强/中/弱 + one short reason, in Chinese>"
      }}
    }}
  ]
}}

Rules that are graded strictly:

1. "zh" is a *translation for readers*, not a gloss. Write flowing academic
   Chinese the way a Chinese journal article would read. Restructure long
   English sentences, split or merge clauses, and drop English word order.
   Never translate word-by-word. Keep a technical term in English in
   parentheses the first time it appears if the Chinese rendering might be
   ambiguous, e.g. 检索增强生成（retrieval-augmented generation, RAG）.
   Do not use markdown, bullets or quotation marks inside "zh".

2. "spans" must be copied character-for-character from the English paragraph
   (no leading/trailing spaces, no ellipsis, no paraphrase). One span is
   2-14 words. Use 2-4 spans per paragraph, and only mark what genuinely
   deserves a reader's attention. Dimension values are exactly:
{dimensions}

3. "note.function" must be one of:
{functions}

4. "note.role" locates the paragraph in the argument chain, e.g.
   "承接上一段对 X 的反驳，把讨论收缩到 Y 这一个变量上". Refer to neighbours when useful.

5. "note.techniques" holds 1-2 entries. Prefer precision over politeness:
   naming a genuine weakness (unsupported generalisation, circular definition,
   metric that cannot separate two explanations, sample that cannot support the
   claim) is more valuable than praise. If the paragraph is merely connective,
   say so plainly.

{glossary}
Paper title: {title}

Paragraphs:

{payload}
"""

OUTLINE_PROMPT = """You have just read the whole paper below. Produce the argument map.

Return exactly this JSON:

{{
  "skeleton": [
    {{"stage": "Question",  "text": "<Chinese, <= 40 chars>"}},
    {{"stage": "Thesis",    "text": "<Chinese, <= 40 chars>"}},
    {{"stage": "Evidence",  "text": "<Chinese, <= 40 chars>"}},
    {{"stage": "Rebuttal",  "text": "<Chinese, <= 40 chars>"}},
    {{"stage": "Conclusion","text": "<Chinese, <= 40 chars>"}}
  ],
  "thesis": "<the author's central claim in one Chinese sentence, <= 80 chars>",
  "strongest": "<the single strongest link in the argument, Chinese, <= 60 chars>",
  "weakest": "<the single weakest link or unhandled objection, Chinese, <= 60 chars>"
}}

All five stages must be present. If the paper has no explicit rebuttal, state
what it *should* have rebutted. Write in Chinese; keep stage names in English.

Paper:
{paper}
"""


@dataclass
class AnnotateOptions:
    batch_size: int = MAX_PARAGRAPHS_PER_BATCH
    words_per_batch: int = MAX_WORDS_PER_BATCH
    cache_dir: Path | None = None
    use_cache: bool = True
    courses: str = ""
    language: str = "zh"
    verbose: bool = True


# ---------------------------------------------------------------------------
# Span localisation
# ---------------------------------------------------------------------------
_QUOTE_MAP = {
    "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
    "\u2013": "-", "\u2014": "-", "\u2212": "-", "\u00a0": " ",
}


def _normalize(text: str) -> tuple[str, list[int]]:
    """Lowercase + strip punctuation-insensitive form, with an index map."""
    out: list[str] = []
    idx: list[int] = []
    for i, ch in enumerate(text):
        c = _QUOTE_MAP.get(ch, ch)
        c = unicodedata.normalize("NFKC", c).lower()
        if c.isspace():
            if out and out[-1] == " ":
                continue
            out.append(" ")
            idx.append(i)
        elif c.isalnum() or c in ".,;:%()[]-/":
            out.append(c)
            idx.append(i)
        else:
            continue
    return "".join(out), idx


def locate_span(paragraph_en: str, quote: str) -> tuple[int, int] | None:
    """Find a quote in the source text; tolerant of case, quotes and dashes."""
    quote = (quote or "").strip().strip(".,;:")
    if len(quote) < 3:
        return None
    direct = paragraph_en.find(quote)
    if direct >= 0:
        return direct, direct + len(quote)

    hay, idx = _normalize(paragraph_en)
    needle, _ = _normalize(quote)
    needle = needle.strip()
    if len(needle) < 3:
        return None
    pos = hay.find(needle)
    if pos >= 0:
        start = idx[pos]
        end = idx[pos + len(needle) - 1] + 1
        return start, end

    # Last resort: the longest verbatim run of words (drops a mangled tail).
    words = [w for w in needle.split(" ") if w]
    while len(words) >= 4:
        words.pop()
        truncated = " ".join(words)
        pos = hay.find(truncated)
        if pos >= 0:
            start = idx[pos]
            end = idx[pos + len(truncated) - 1] + 1
            return start, end
    return None


def resolve_overlaps(spans: Sequence[Span]) -> list[Span]:
    """Drop spans that overlap an earlier (higher-priority) one."""
    ordered = sorted(
        [s for s in spans if s.located],
        key=lambda s: (s.start, -(s.end - s.start)),
    )
    kept: list[Span] = []
    for span in ordered:
        if kept and span.start < kept[-1].end:
            if span.end <= kept[-1].end:
                continue
            span.start = kept[-1].end
            if span.end - span.start < 8:
                continue
        kept.append(span)
    return kept


# ---------------------------------------------------------------------------
# Cache
# ---------------------------------------------------------------------------
class Cache:
    """On-disk memo of batch answers.

    ``enabled=False`` must really disable IO — otherwise ``--no-cache`` silently
    keeps reading the default cache directory and users get stale annotations
    with no way to tell why. ``cache_dir=None`` therefore means "use the default
    location", while ``enabled=False`` means "do not use a cache at all".
    """

    def __init__(self, directory: Path | None, enabled: bool = True) -> None:
        self.enabled = enabled
        self.dir: Path | None = None
        if enabled:
            self.dir = directory or Path.home() / ".cache" / "paperlens"
            self.dir.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        assert self.dir is not None
        return self.dir / f"{key}.json"

    def get(self, key: str) -> dict | None:
        if not self.enabled:
            return None
        p = self._path(key)
        if p.exists():
            try:
                return json.loads(p.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                return None
        return None

    def set(self, key: str, value: dict) -> None:
        if not self.enabled:
            return
        self._path(key).write_text(
            json.dumps(value, ensure_ascii=False, indent=1), encoding="utf-8"
        )


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------
def _batches(paragraphs: Sequence[Paragraph], size: int, words: int) -> Iterable[list[Paragraph]]:
    batch: list[Paragraph] = []
    count = 0
    for p in paragraphs:
        w = len(p.en.split())
        if batch and (len(batch) >= size or count + w > words):
            yield batch
            batch, count = [], 0
        batch.append(p)
        count += w
    if batch:
        yield batch


def _payload(batch: Sequence[Paragraph]) -> str:
    parts = []
    for p in batch:
        parts.append(f'<paragraph id="{p.id}" section="{p.section}">\n{p.en}\n</paragraph>')
    return "\n\n".join(parts)


def _glossary_block(glossary: dict[str, str]) -> str:
    if not glossary:
        return ""
    pairs = "; ".join(f"{en} = {zh}" for en, zh in list(glossary.items())[:40])
    return f"Terminology already fixed earlier in this paper (keep it consistent):\n{pairs}\n"


def _sanitize_zh(text: str) -> str:
    text = re.sub(r"^```.*?\n|```$", "", text or "", flags=re.S).strip()
    text = re.sub(r"^\s*(译文|translation)\s*[:：]\s*", "", text, flags=re.I)
    return re.sub(r"\s+", " ", text).strip()


def annotate(
    extracted: ExtractResult,
    client: LLMClient | None,
    options: AnnotateOptions | None = None,
    *,
    demo_data: dict | None = None,
) -> Report:
    """Build a Report from extracted text, either via LLM or via a demo fixture."""
    options = options or AnnotateOptions()

    sections: list[Section] = []
    flat: list[Paragraph] = []
    for sec_index, raw in enumerate(extracted.sections, start=1):
        section = Section(
            id=f"s{sec_index}", number=raw.number, title=raw.title
        )
        for text in raw.paragraphs:
            paragraph = Paragraph(
                id=f"p{len(flat) + 1:03d}", section=section.id, en=text
            )
            section.paragraphs.append(paragraph)
            flat.append(paragraph)
        sections.append(section)

    report = Report(
        meta=ReportMeta(
            title=extracted.title or "Untitled paper",
            authors=extracted.authors,
            course=options.courses,
            source=extracted.source,
            language=options.language,
        ),
        sections=sections,
        warnings=list(extracted.warnings),
    )

    if demo_data is not None:
        _apply_demo(report, demo_data)
    else:
        if client is None:
            raise LLMError("No client and no demo data: pass --demo or configure a provider.")
        _annotate_with_llm(report, flat, client, options)
        _outline(report, flat, client)

    locate_all(report)
    _finalize(report, options)
    return report


def _annotate_with_llm(
    report: Report, flat: list[Paragraph], client: LLMClient, options: AnnotateOptions
) -> None:
    cache = Cache(options.cache_dir, enabled=options.use_cache)
    glossary: dict[str, str] = {}
    total_batches = sum(
        1 for _ in _batches(flat, options.batch_size, options.words_per_batch)
    )
    done = 0

    for batch in _batches(flat, options.batch_size, options.words_per_batch):
        done += 1
        key = content_hash(
            "v2", client.provider.model, "\n".join(p.en for p in batch)
        )
        cached = cache.get(key)
        if cached:
            result = cached
            if options.verbose:
                print(f"  [{done}/{total_batches}] cache hit ({len(batch)} paragraphs)")
        else:
            prompt = BATCH_PROMPT.format(
                dimensions=DIMENSION_SPEC,
                functions="\n".join(f"  - {f}" for f in PARAGRAPH_FUNCTIONS),
                glossary=_glossary_block(glossary),
                title=report.meta.title,
                payload=_payload(batch),
            )
            messages = [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ]
            try:
                result = client.chat_json(messages)
            except LLMError:
                raise
            except Exception as exc:  # noqa: BLE001
                raise LLMError(f"Batch {done} failed: {exc}") from exc
            # Never memoise an empty answer: a single malformed response would
            # otherwise be replayed from disk on every later run, making the
            # report permanently empty with no visible cause.
            if result.get("paragraphs"):
                cache.set(key, result)
            if options.verbose:
                print(f"  [{done}/{total_batches}] annotated {len(batch)} paragraphs")

        by_id = {p.get("id"): p for p in (result.get("paragraphs") or [])}
        for paragraph in batch:
            data = by_id.get(paragraph.id)
            if not data:
                report.warnings.append(f"{paragraph.id}: model skipped this paragraph.")
                continue
            paragraph.zh = _sanitize_zh(data.get("zh", ""))
            note_raw = data.get("note") or {}
            paragraph.note = Note(
                function=note_raw.get("function", ""),
                role=note_raw.get("role", ""),
                techniques=list(note_raw.get("techniques") or []),
                verdict=note_raw.get("verdict", ""),
            ).normalized()
            paragraph.spans = [
                Span(text=s.get("text", "").strip(), type=s.get("type", ""))
                for s in (data.get("spans") or [])
                if s.get("type") in DIMENSIONS and s.get("text")
            ]
            for term in data.get("glossary") or []:
                if isinstance(term, dict) and term.get("en") and term.get("zh"):
                    glossary[term["en"]] = term["zh"]

        if not any(p.zh for p in batch):
            report.warnings.append(
                f"Batch {done}: no translations returned — check the model's JSON mode support."
            )


def _outline(report: Report, flat: list[Paragraph], client: LLMClient) -> None:
    condensed = []
    budget = 0
    for p in flat:
        snippet = p.en if len(p.en) < 420 else p.en[:420] + "…"
        condensed.append(snippet)
        budget += len(snippet.split())
        if budget > 6500:
            break
    prompt = OUTLINE_PROMPT.format(paper="\n\n".join(condensed))
    try:
        data = client.chat_json(
            [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            max_tokens=1200,
        )
    except Exception as exc:  # noqa: BLE001
        report.warnings.append(f"Outline generation failed: {exc}")
        return
    report.outline = Outline(
        skeleton=[
            OutlineStage(stage=s.get("stage", ""), text=s.get("text", ""))
            for s in (data.get("skeleton") or [])
        ],
        thesis=data.get("thesis", ""),
        strongest=data.get("strongest", ""),
        weakest=data.get("weakest", ""),
    ).normalized()


def _apply_demo(report: Report, data: dict) -> None:
    meta = data.get("meta") or {}
    for key, value in meta.items():
        if hasattr(report.meta, key) and value:
            setattr(report.meta, key, value)
    if report.meta.course:
        pass  # CLI-supplied course wins
    elif data.get("meta", {}).get("course"):
        report.meta.course = data["meta"]["course"]

    paragraphs = {p.id: p for p in report.paragraphs}
    for entry in data.get("paragraphs") or []:
        p = paragraphs.get(entry.get("id"))
        if not p:
            continue
        p.zh = entry.get("zh", "")
        note = entry.get("note") or {}
        p.note = Note(
            function=note.get("function", ""),
            role=note.get("role", ""),
            techniques=list(note.get("techniques") or []),
            verdict=note.get("verdict", ""),
        ).normalized()
        p.spans = [
            Span(text=s.get("text", ""), type=s.get("type", ""))
            for s in (entry.get("spans") or [])
            if s.get("type") in DIMENSIONS and s.get("text")
        ]

    outline = data.get("outline") or {}
    report.outline = Outline(
        skeleton=[
            OutlineStage(stage=s.get("stage", ""), text=s.get("text", ""))
            for s in (outline.get("skeleton") or [])
        ],
        thesis=outline.get("thesis", ""),
        strongest=outline.get("strongest", ""),
        weakest=outline.get("weakest", ""),
    ).normalized()


def locate_all(report: Report) -> None:
    for paragraph in report.paragraphs:
        for span in paragraph.spans:
            hit = locate_span(paragraph.en, span.text)
            if hit:
                span.start, span.end = hit
        before = len(paragraph.spans)
        paragraph.spans = resolve_overlaps(paragraph.spans)
        paragraph.located = len(paragraph.spans)
        if before != paragraph.located:
            report.warnings.append(
                f"{paragraph.id}: {before - paragraph.located} span(s) not found verbatim and were dropped."
            )


def _finalize(report: Report, options: AnnotateOptions) -> None:
    from datetime import datetime

    if not report.meta.generated_at:
        report.meta.generated_at = datetime.now().strftime("%Y-%m-%d %H:%M")
    missing = [p.id for p in report.paragraphs if not p.zh]
    if missing:
        report.warnings.append(
            f"{len(missing)} paragraph(s) have no translation: {', '.join(missing[:6])}"
        )
    if not report.outline.thesis:
        report.warnings.append("Outline is incomplete; the bottom summary will render partial.")
