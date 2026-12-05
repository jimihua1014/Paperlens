"""Render a Report into a single self-contained HTML file.

No template engine: the page is assembled from small, explicit builder
functions so that the output has zero runtime dependencies and the layout is
easy to reason about when you are staring at a broken `<mark>`.
"""

from __future__ import annotations

import html
import re
from pathlib import Path

from .schema import (
    DIMENSION_ORDER,
    DIMENSIONS,
    FUNCTION_ZH,
    Paragraph,
    Report,
    Section,
    Span,
)

_TEMPLATE_DIR = Path(__file__).parent / "templates"


def _asset(name: str) -> str:
    return (_TEMPLATE_DIR / name).read_text(encoding="utf-8")


def esc(text: str) -> str:
    return html.escape(text or "", quote=False)


def esc_attr(text: str) -> str:
    return html.escape(text or "", quote=True)


# ---------------------------------------------------------------------------
# Fragments
# ---------------------------------------------------------------------------
def render_english(paragraph: Paragraph) -> str:
    """Splice <mark> tags into the English text at the located offsets."""
    spans = sorted(
        [s for s in paragraph.spans if s.located and 0 <= s.start < s.end <= len(paragraph.en)],
        key=lambda s: s.start,
    )
    if not spans:
        return esc(paragraph.en)
    out: list[str] = []
    cursor = 0
    for span in spans:
        if span.start < cursor:
            continue
        out.append(esc(paragraph.en[cursor : span.start]))
        label = DIMENSIONS[span.type]["label_zh"]
        out.append(
            f'<mark class="hl" data-dim="{span.type}" '
            f'title="{esc_attr(label)}">{esc(paragraph.en[span.start:span.end])}</mark>'
        )
        cursor = span.end
    out.append(esc(paragraph.en[cursor:]))
    return "".join(out)


def render_note(paragraph: Paragraph) -> str:
    note = paragraph.note
    techniques = "".join(f"<li>{esc(t)}</li>" for t in note.techniques)
    verdict = f'<div class="verdict">{esc(note.verdict)}</div>' if note.verdict else ""
    return f"""      <aside class="note" data-color="{note.color}" data-pid="{paragraph.id}">
        <div class="note-top">
          <span class="fn-chip">{esc(note.function_zh)}</span>
          <span class="fn-en">{esc(note.function)}</span>
        </div>
        <div class="note-row">
          <div class="note-label">Role</div>
          <div class="note-body"><p>{esc(note.role)}</p></div>
        </div>
        <div class="note-row">
          <div class="note-label">Move</div>
          <div class="note-body"><ul class="techniques">{techniques}</ul></div>
        </div>
        {verdict}
      </aside>"""


def render_paragraph(paragraph: Paragraph) -> str:
    return f"""    <article class="para" data-pid="{paragraph.id}">
      <div class="para-head">
        <span class="pnum">{paragraph.id.upper()}</span>
        <span class="hint">原文 / English</span>
      </div>
      <p class="en" lang="en">{render_english(paragraph)}</p>
      <div class="zh" lang="zh-CN">{esc(paragraph.zh) or '<em style="color:#a09280">（本段暂无译文）</em>'}</div>
    </article>
{render_note(paragraph)}"""


def render_section(section: Section, index: int) -> str:
    number = esc(section.number)
    title = esc(section.title)
    num_html = f'<span class="num">{number}</span>' if number else ""
    body = "\n".join(render_paragraph(p) for p in section.paragraphs)
    highlights = sum(len([s for s in p.spans if s.located]) for p in section.paragraphs)
    return f"""    <header class="section-head" id="{section.id}">
      <h2>{num_html}{title}</h2>
      <div class="sub">{len(section.paragraphs)} 段 · {highlights} 处标注 · close reading</div>
    </header>
{body}"""


def render_legend(report: Report) -> str:
    counts = report.dim_counts
    chips = []
    for key in DIMENSION_ORDER:
        meta = DIMENSIONS[key]
        chips.append(
            f'<button class="chip" data-dim="{key}" aria-pressed="true" '
            f'style="--hl:var(--hl-{key});--hi:var(--hi-{key})">'
            f'<span class="swatch"></span>{esc(meta["label_zh"])}'
            f'<span class="count">{counts.get(key, 0)}</span></button>'
        )
    return "\n      ".join(chips)


def render_nav(report: Report) -> str:
    links = []
    for section in report.sections:
        num = f'<span class="num">{esc(section.number)}</span>' if section.number else ""
        links.append(
            f'<a href="#{section.id}" data-target="{section.id}">{num}{esc(section.title)}</a>'
        )
    return "\n        ".join(links)


def render_outline(report: Report) -> str:
    outline = report.outline
    if not (outline.skeleton or outline.thesis):
        return ""
    stages = []
    for i, stage in enumerate(outline.skeleton, start=1):
        stages.append(
            f"""        <div class="stage">
          <span class="stage-dot">{i}</span>
          <div class="stage-name">{esc(stage.stage)} · {esc(stage.stage_zh)}</div>
          <div class="stage-text">{esc(stage.text)}</div>
        </div>"""
        )
    claims = f"""      <div class="claim thesis">
        <div class="k">核心主张 / one-sentence thesis</div>
        <div class="v">{esc(outline.thesis) or "—"}</div>
      </div>
      <div class="claim strong">
        <div class="k">论证最强处 / strongest link</div>
        <div class="v">{esc(outline.strongest) or "—"}</div>
      </div>
      <div class="claim weak">
        <div class="k">论证最弱处 / weakest link</div>
        <div class="v">{esc(outline.weakest) or "—"}</div>
      </div>"""
    return f"""  <section class="outline" id="outline">
    <h2>论证结构总览</h2>
    <p class="lede">问题 → 论点 → 证据 → 反驳 → 结论</p>
    <div class="skeleton">
{chr(10).join(stages)}
    </div>
    <div class="claims">
{claims}
    </div>
  </section>"""


def render_warnings(report: Report) -> str:
    if not report.warnings:
        return ""
    items = "".join(f"<li>{esc(w)}</li>" for w in report.warnings[:20])
    return f"""  <details class="warnings">
    <summary>{len(report.warnings)} build note(s) — click to inspect</summary>
    <ul>{items}</ul>
  </details>"""


def render_stats(report: Report) -> str:
    stats = report.stats()
    cells = [
        (stats["paragraphs"], "paragraphs"),
        (stats["spans"], "highlights"),
        (stats["sections"], "sections"),
        (f'{int(stats["locate_rate"] * 100)}%', "span match"),
    ]
    return "\n        ".join(
        f'<div class="stat"><div class="n">{value}</div><div class="k">{label}</div></div>'
        for value, label in cells
    )


# ---------------------------------------------------------------------------
# Page
# ---------------------------------------------------------------------------
PAGE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} · 文献批注报告</title>
<meta name="generator" content="PaperLens">
<meta name="description" content="Bilingual close-reading report: {title}">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Lora:ital,wght@0,400;0,500;0,600;1,400&family=IBM+Plex+Sans:wght@400;500;600&family=Noto+Serif+SC:wght@400;500&display=swap" rel="stylesheet">
<style>
{css}
</style>
</head>
<body>
<div id="progress"></div>

<header class="masthead">
  <div class="wrap">
    <div class="eyebrow">
      <span class="tag">PaperLens · close reading</span>
      {course}
      <span>生成于 {generated_at}</span>
    </div>
    <h1>{title}</h1>
    <div class="byline">
      {byline}
    </div>
    <div class="masthead-stats">
        {stats}
    </div>
  </div>
</header>

<section class="legend">
  <div class="wrap legend-inner">
    <span class="legend-title">分析维度</span>
      {legend}
    <span class="legend-hint">点击图例可隐藏该类高亮 · J / K 跳段</span>
  </div>
</section>

<nav class="section-nav" id="sectionNav">
  <div class="wrap">
        {nav}
    <div class="nav-endlinks"><a href="#outline">总览 ↓</a></div>
  </div>
</nav>

<main>
  <div class="wrap">
    <div class="paper-grid">
{body}
    </div>
{outline}
{warnings}
    <footer class="report-footer">
      <span class="brand">PaperLens</span>
      <span>原文 {words} 词 · {paragraphs} 段 · {spans} 处标注</span>
      <span>model: {model}</span>
      <span>source: {source}</span>
    </footer>
  </div>
</main>

<script>
{js}
</script>
</body>
</html>
"""


_PLACEHOLDER_RE = re.compile(
    r"\{(title|css|js|course|generated_at|byline|stats|legend|nav|body|outline|"
    r"warnings|words|paragraphs|spans|model|source)\}"
)


def _fill(page: str, mapping: dict[str, str]) -> str:
    """Single-pass substitution so injected content is never re-scanned."""
    return _PLACEHOLDER_RE.sub(lambda m: mapping["{" + m.group(1) + "}"], page)


def render(report: Report) -> str:
    meta = report.meta
    stats = report.stats()

    course = f'<span>{esc(meta.course)}</span>' if meta.course else ""
    byline_bits = []
    if meta.authors:
        byline_bits.append(f"<span><b>作者</b> {esc(meta.authors)}</span>")
    if meta.venue:
        byline_bits.append(f"<span><b>来源</b> {esc(meta.venue)}</span>")
    byline_bits.append('<span><b>体例</b> 英中双语对照 · 逐段中文批注</span>')

    body = "\n".join(render_section(s, i) for i, s in enumerate(report.sections, 1))

    mapping = {
        "{title}": esc(meta.display_title()),
        "{css}": _asset("report.css"),
        "{js}": _asset("report.js"),
        "{course}": course,
        "{generated_at}": esc(meta.generated_at or "—"),
        "{byline}": "\n      ".join(byline_bits),
        "{stats}": render_stats(report),
        "{legend}": render_legend(report),
        "{nav}": render_nav(report),
        "{body}": body,
        "{outline}": render_outline(report),
        "{warnings}": render_warnings(report),
        "{words}": str(stats["words"]),
        "{paragraphs}": str(stats["paragraphs"]),
        "{spans}": str(stats["spans"]),
        "{model}": esc(meta.model or "demo fixture"),
        "{source}": esc(meta.source or "—"),
    }
    return _fill(PAGE, mapping)


def write(report: Report, path: str | Path) -> Path:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(report), encoding="utf-8")
    return out


# ---------------------------------------------------------------------------
# Self-check (used by `paperlens check` and by the test suite)
# ---------------------------------------------------------------------------
_TAG_RE = re.compile(r"<(/?)([a-zA-Z][a-zA-Z0-9]*)\b[^>]*?(/?)>")
_VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}


def check_html(text: str) -> list[str]:
    """Structural self-check: placeholders, required blocks, tag balance."""
    problems: list[str] = []
    if "{" + "title}" in text or "{css}" in text or "{body}" in text:
        problems.append("Unreplaced template placeholder found.")
    if "<main>" not in text:
        problems.append("Missing <main> element.")
    if "class=\"paper-grid\"" not in text:
        problems.append("Missing .paper-grid — the two-column layout did not render.")

    stack: list[str] = []
    for match in _TAG_RE.finditer(text):
        closing, name, self_close = match.group(1), match.group(2).lower(), match.group(3)
        if name in _VOID or self_close:
            continue
        if closing:
            if not stack:
                problems.append(f"Unbalanced closing tag </{name}>.")
                break
            if stack[-1] != name:
                problems.append(f"Mismatched tags: <{stack[-1]}> closed by </{name}>.")
                break
            stack.pop()
        else:
            stack.append(name)
    if stack:
        problems.append(f"Unclosed tag(s): {', '.join(stack[:5])}.")
    return problems


def audit(report: Report) -> list[str]:
    """Content-level sanity notes that a structural check cannot see.

    Kept separate from `check_html` on purpose: a report with no highlights is
    structurally valid, it just means the annotator (or the model) came back
    empty — which the reader deserves to know about before submitting it.
    """
    notes: list[str] = []
    stats = report.stats()
    if not stats["paragraphs"]:
        notes.append("The report has no paragraphs.")
        return notes
    if not stats["spans"]:
        notes.append("No highlights at all: the annotator returned no spans for any paragraph.")
    elif stats["located"] == 0:
        notes.append(
            f"0 of {stats['spans']} highlights could be located in the source text — "
            "the quotes do not match the extracted paragraphs."
        )
    elif stats["locate_rate"] < 0.8:
        notes.append(
            f"Only {stats['locate_rate']:.0%} of highlights located verbatim "
            f"({stats['located']}/{stats['spans']}); the rest were dropped."
        )
    missing_zh = [p.id for p in report.paragraphs if not p.zh.strip()]
    if missing_zh:
        notes.append(f"{len(missing_zh)} paragraph(s) have no Chinese translation: {', '.join(missing_zh[:6])}.")
    if not report.outline.thesis:
        notes.append("The argument outline is empty (no one-sentence thesis).")
    return notes
