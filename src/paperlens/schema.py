"""Data model for a PaperLens report.

Everything that ends up in the HTML is described here, so the renderer never
has to guess about missing fields and the LLM layer has one contract to hit.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field, asdict
from typing import Any, Iterable

# --------------------------------------------------------------------------
# The five annotation dimensions. Order matters: it is the paint order used by
# the renderer, so narrower / rarer dimensions must come later.
# --------------------------------------------------------------------------
DIMENSIONS: dict[str, dict[str, str]] = {
    "thesis": {
        "label_en": "Core argument / thesis",
        "label_zh": "核心论点",
        "color": "yellow",
    },
    "term": {
        "label_en": "Key concept / terminology",
        "label_zh": "关键概念",
        "color": "red",
    },
    "evidence": {
        "label_en": "Empirical evidence / data",
        "label_zh": "实证证据",
        "color": "blue",
    },
    "concession": {
        "label_en": "Concession / rebuttal",
        "label_zh": "让步与反驳",
        "color": "green",
    },
    "method": {
        "label_en": "Methodological note",
        "label_zh": "方法论说明",
        "color": "purple",
    },
}

DIMENSION_ORDER: tuple[str, ...] = ("thesis", "term", "evidence", "concession", "method")

# Paragraph functions the annotator is allowed to emit. Kept as a whitelist so a
# sloppy model response degrades to "Unclassified" instead of inventing labels
# that break the legend.
PARAGRAPH_FUNCTIONS: tuple[str, ...] = (
    "Abstract / overview",
    "Framing the problem",
    "Defining terms",
    "Stating the thesis",
    "Reviewing prior work",
    "Methodology",
    "Providing evidence",
    "Conceding a limitation",
    "Rebuttal",
    "Discussion / interpretation",
    "Conclusion",
    "Transition",
)

FUNCTION_ZH: dict[str, str] = {
    "Abstract / overview": "摘要 / 概览",
    "Framing the problem": "引出问题",
    "Defining terms": "界定概念",
    "Stating the thesis": "提出论点",
    "Reviewing prior work": "文献回顾",
    "Methodology": "方法说明",
    "Providing evidence": "提供证据",
    "Conceding a limitation": "承认局限",
    "Rebuttal": "反驳异议",
    "Discussion / interpretation": "讨论与解读",
    "Conclusion": "总结",
    "Transition": "过渡",
}

# Which colour a note card inherits, by paragraph function. Evidence paragraphs
# get the blue edge, concessions the green one, and so on — this is what makes
# the right column readable at a glance without any extra chrome.
FUNCTION_COLOR: dict[str, str] = {
    "Abstract / overview": "navy",
    "Framing the problem": "yellow",
    "Defining terms": "red",
    "Stating the thesis": "yellow",
    "Reviewing prior work": "red",
    "Methodology": "purple",
    "Providing evidence": "blue",
    "Conceding a limitation": "green",
    "Rebuttal": "green",
    "Discussion / interpretation": "blue",
    "Conclusion": "yellow",
    "Transition": "navy",
}

ARGUMENT_STAGES: tuple[str, ...] = (
    "Question",
    "Thesis",
    "Evidence",
    "Rebuttal",
    "Conclusion",
)

STAGE_ZH: dict[str, str] = {
    "Question": "问题",
    "Thesis": "论点",
    "Evidence": "证据",
    "Rebuttal": "反驳",
    "Conclusion": "结论",
}


def _clean(text: str) -> str:
    """Collapse whitespace but keep the original wording intact."""
    return re.sub(r"\s+", " ", (text or "")).strip()


@dataclass
class Span:
    """A highlighted quote inside the English paragraph."""

    text: str
    type: str
    start: int = -1
    end: int = -1

    @property
    def color(self) -> str:
        return DIMENSIONS.get(self.type, DIMENSIONS["term"])["color"]

    @property
    def located(self) -> bool:
        return self.start >= 0 and self.end > self.start


@dataclass
class Note:
    """The right-column annotation for one paragraph."""

    function: str = "Transition"
    role: str = ""
    techniques: list[str] = field(default_factory=list)
    # Optional: only present in demo data / when the model volunteers a verdict.
    verdict: str = ""

    def normalized(self) -> "Note":
        function = self.function if self.function in PARAGRAPH_FUNCTIONS else "Transition"
        techniques = [_clean(t) for t in self.techniques if _clean(t)]
        return Note(
            function=function,
            role=_clean(self.role) or "Carries the argument forward without adding a new claim.",
            techniques=techniques or ["No notable move — this paragraph mainly connects the previous claim to the next."],
            verdict=_clean(self.verdict),
        )

    @property
    def color(self) -> str:
        return FUNCTION_COLOR.get(self.function, "navy")

    @property
    def function_zh(self) -> str:
        return FUNCTION_ZH.get(self.function, self.function)


@dataclass
class Paragraph:
    id: str
    section: str
    en: str
    zh: str = ""
    spans: list[Span] = field(default_factory=list)
    note: Note = field(default_factory=Note)
    # Populated by the locator; not part of the LLM contract.
    located: int = 0

    @property
    def order(self) -> int:
        m = re.search(r"(\d+)$", self.id)
        return int(m.group(1)) if m else 0


@dataclass
class Section:
    id: str
    number: str
    title: str
    paragraphs: list[Paragraph] = field(default_factory=list)


@dataclass
class OutlineStage:
    stage: str
    text: str

    @property
    def stage_zh(self) -> str:
        return STAGE_ZH.get(self.stage, self.stage)


@dataclass
class Outline:
    skeleton: list[OutlineStage] = field(default_factory=list)
    thesis: str = ""
    strongest: str = ""
    weakest: str = ""

    def normalized(self) -> "Outline":
        stages = [s for s in self.skeleton if s.stage in ARGUMENT_STAGES and _clean(s.text)]
        seen: set[str] = set()
        unique: list[OutlineStage] = []
        for s in stages:
            if s.stage in seen:
                continue
            seen.add(s.stage)
            unique.append(OutlineStage(s.stage, _clean(s.text)))
        order = {name: i for i, name in enumerate(ARGUMENT_STAGES)}
        unique.sort(key=lambda s: order[s.stage])
        return Outline(
            skeleton=unique,
            thesis=_clean(self.thesis),
            strongest=_clean(self.strongest),
            weakest=_clean(self.weakest),
        )


@dataclass
class ReportMeta:
    title: str = "Untitled paper"
    authors: str = ""
    venue: str = ""
    course: str = ""
    source: str = ""
    generated_at: str = ""
    model: str = ""
    language: str = "zh"

    def display_title(self) -> str:
        return _clean(self.title) or "Untitled paper"


@dataclass
class Report:
    meta: ReportMeta = field(default_factory=ReportMeta)
    sections: list[Section] = field(default_factory=list)
    outline: Outline = field(default_factory=Outline)
    warnings: list[str] = field(default_factory=list)

    # -- derived helpers ---------------------------------------------------
    @property
    def paragraphs(self) -> list[Paragraph]:
        return [p for s in self.sections for p in s.paragraphs]

    @property
    def span_count(self) -> int:
        return sum(len(p.spans) for p in self.paragraphs)

    @property
    def dim_counts(self) -> dict[str, int]:
        counts = {k: 0 for k in DIMENSION_ORDER}
        for p in self.paragraphs:
            for s in p.spans:
                if s.type in counts:
                    counts[s.type] += 1
        return counts

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @staticmethod
    def from_dict(data: dict[str, Any]) -> "Report":
        meta = ReportMeta(**{k: v for k, v in (data.get("meta") or {}).items() if k in ReportMeta.__annotations__})
        outline_raw = data.get("outline") or {}
        outline = Outline(
            skeleton=[
                OutlineStage(stage=s.get("stage", ""), text=s.get("text", ""))
                for s in outline_raw.get("skeleton") or []
            ],
            thesis=outline_raw.get("thesis", ""),
            strongest=outline_raw.get("strongest", ""),
            weakest=outline_raw.get("weakest", ""),
        ).normalized()

        sections: list[Section] = []
        for s_raw in data.get("sections") or []:
            paragraphs: list[Paragraph] = []
            for p_raw in s_raw.get("paragraphs") or []:
                note_raw = p_raw.get("note") or {}
                note = Note(
                    function=note_raw.get("function", ""),
                    role=note_raw.get("role", ""),
                    techniques=list(note_raw.get("techniques") or []),
                    verdict=note_raw.get("verdict", ""),
                ).normalized()
                spans = [
                    Span(text=sp.get("text", ""), type=sp.get("type", ""))
                    for sp in (p_raw.get("spans") or [])
                    if sp.get("text") and sp.get("type") in DIMENSIONS
                ]
                paragraphs.append(
                    Paragraph(
                        id=p_raw.get("id") or f"p{len(paragraphs) + 1}",
                        section=s_raw.get("id", ""),
                        en=_clean(p_raw.get("en", "")),
                        zh=_clean(p_raw.get("zh", "")),
                        spans=spans,
                        note=note,
                    )
                )
            sections.append(
                Section(
                    id=s_raw.get("id") or f"s{len(sections) + 1}",
                    number=s_raw.get("number", ""),
                    title=s_raw.get("title", ""),
                    paragraphs=paragraphs,
                )
            )
        return Report(
            meta=meta,
            sections=sections,
            outline=outline,
            warnings=list(data.get("warnings") or []),
        )

    def stats(self) -> dict[str, Any]:
        paras = self.paragraphs
        located = sum(p.located for p in paras)
        total = self.span_count or 1
        return {
            "paragraphs": len(paras),
            "sections": len(self.sections),
            "spans": self.span_count,
            "located": located,
            "locate_rate": round(located / total, 3),
            "words": sum(len(p.en.split()) for p in paras),
            "dimensions": self.dim_counts,
        }


def content_hash(*parts: str) -> str:
    h = hashlib.sha256()
    for part in parts:
        h.update((part or "").encode("utf-8"))
        h.update(b"\x00")
    return h.hexdigest()[:24]


def iter_paragraphs(sections: Iterable[Section]) -> Iterable[tuple[Section, Paragraph]]:
    for section in sections:
        for paragraph in section.paragraphs:
            yield section, paragraph
