# PaperLens

**Drop in a paper, get a bilingual close-reading report as one HTML file.**

PaperLens reads an academic paper, then writes a single self-contained `.html` page where every paragraph sits next to a Chinese translation and a Chinese annotation card — and every sentence that carries argumentative weight is colour-coded by *what job it does*.

Built for the way reading assignments actually work: read the English, check the translation when a clause fights back, then look right to see what the paragraph is *doing* in the argument.

![PaperLens report — masthead, colour legend, sticky section nav, English/Chinese two-column body](examples/shot-desktop.png)

![Argument structure outline — five-stage skeleton plus thesis / strongest link / weakest link](examples/shot-outline.png)

---

## What it produces

One HTML file. No build step, no JS framework, no server, no CDN required to open it.

| Element | Detail |
| --- | --- |
| **Masthead** | Paper title, course label, author/venue line, and four counters (paragraphs, highlights, sections, span-match rate) |
| **Colour legend** | Five argument dimensions, clickable to mute a category · counts included |
| **Sticky section nav** | Jumps to any section, plus a "总览 ↓" jump to the outline; highlights the section you are reading |
| **Left column** | English original in Lora, with `<mark>` highlights; underneath it the Chinese translation (paraphrase, not word-for-word) on a beige panel with a thin rule |
| **Right column** | Per-paragraph annotation card: **paragraph function** → **logical role** → **argumentative move(s) / potential weak point** → a one-line verdict on strength |
| **Outline** | Bottom section: five-stage skeleton (question → thesis → evidence → rebuttal → conclusion), a one-sentence thesis, plus the strongest and weakest link in the argument |
| **Responsive** | Two columns ≥1080px, single column below; print stylesheet included |

The five dimensions:

| Colour | Dimension | What gets marked |
| --- | --- | --- |
| Yellow | 核心论点 / thesis | The claim the paragraph exists to establish |
| Red | 关键概念 / term | Terms whose definition the argument depends on |
| Blue | 实证证据 / evidence | Numbers, datasets, experimental results |
| Green | 让步 / concession | Objections raised and handled, scope limits admitted |
| Purple | 方法论 / method | How the study was run, what was measured, how it was computed |

---

## Quickstart

```bash
git clone https://github.com/jimihua1014/paperlens.git
cd paperlens
pip install -e .            # core: standard library only
pip install -e ".[pdf]"     # + PyMuPDF, needed only for .pdf input

# 1) See the finished artefact first — no API key, no network
paperlens demo -o demo-report.html
#    or: paperlens build --demo -o demo-report.html

# 2) Annotate a real paper
export PAPERLENS_API_KEY=sk-...            # or DEEPSEEK_API_KEY / OPENAI_API_KEY / …
paperlens build paper.pdf -o report.html --course "Academic Writing · Week 6"

# 3) Validate the result
paperlens check report.html
```

`paperlens demo` renders the bundled 10-paragraph fixture paper, so a fresh clone produces a complete report before you configure anything.

---

## Providers

Any OpenAI-compatible `/chat/completions` endpoint works. Presets:

| `--provider` | Base URL | Default model | Key from |
| --- | --- | --- | --- |
| `deepseek` (default) | `https://api.deepseek.com/v1` | `deepseek-chat` | `DEEPSEEK_API_KEY` |
| `openai` | `https://api.openai.com/v1` | `gpt-4o-mini` | `OPENAI_API_KEY` |
| `moonshot` | `https://api.moonshot.cn/v1` | `moonshot-v1-32k` | `MOONSHOT_API_KEY` |
| `zhipu` | `https://open.bigmodel.cn/api/paas/v4` | `glm-4-plus` | `ZHIPU_API_KEY` |
| `ollama` | `http://localhost:11434/v1` | `qwen2.5:14b-instruct` | — (local) |
| `lmstudio` | `http://localhost:1234/v1` | `local-model` | — (local) |

Anything else: `--base-url https://your-gateway/v1 --model your-model`.

Environment variables: `PAPERLENS_API_KEY`, `PAPERLENS_PROVIDER`, `PAPERLENS_MODEL`.

```bash
# fully offline annotation with a local model
paperlens build paper.pdf --provider ollama --model qwen2.5:14b-instruct
```

A typical 10-paragraph paper costs a handful of requests (one per batch of ~6 paragraphs plus one for the outline) and lands in the low tens of thousands of tokens.

---

## CLI

```
paperlens build <input> [-o report.html] [options]
paperlens demo  [-o report.html]        # alias for build --demo
paperlens check <report.html>           # structural self-check
```

| Flag | Meaning |
| --- | --- |
| `-o, --output` | Output path (default `report.html`) |
| `--course` | Course line shown in the masthead |
| `--title` | Override the detected paper title |
| `--provider / --model / --base-url / --api-key` | Provider resolution (flags > env vars) |
| `--batch-size` | Paragraphs per request (default 6) — lower it if a model truncates |
| `--cache-dir / --no-cache` | Annotation cache (`~/.cache/paperlens` by default) |
| `--demo` | Render the bundled fixture, ignore the input file |
| `--open` | Open the result in a browser |
| `-q, --quiet` | Less chatter |

Exit codes: `0` ok · `1` provider/IO error · `2` bad usage · `130` interrupted.

---

## How it works

```
PDF / Markdown / text
        │  extract.py   layout-aware parse → Section[] → Paragraph[]
        ▼
   batching + prompt    annotate.py   ← one request per ~6 paragraphs
        │                             ← strict JSON out, glossary carried forward
        ▼
   span location         "quote" → exact offsets, deterministic, no LLM arithmetic
        │
        ▼
   Report dataclass      schema.py  (JSON-serialisable → --cache, --dry-run, tests)
        │
        ▼
   single-file HTML      render.py  (hand-written builders, no template engine)
```

Two decisions carry most of the design:

**1. Highlights are located by the program, not by the model.** Asking an LLM for character offsets produces highlights that drift by a few characters on long paragraphs and quietly corrupt the page. PaperLens asks instead for the *exact quoted text* of each span and then locates it in three escalating passes: exact `str.find`, then an NFKC-normalised match with an index map back to the original (so curly quotes, ligatures and non-breaking spaces still resolve), then a truncated word-sequence retry for spans the model paraphrased slightly. Anything that still fails is dropped and reported in the footer — the report is never wrong-silently, and the fixture renders at **100% located**.

**2. Overlaps are resolved geometrically.** Spans are sorted by start offset and any span that would start inside an already-accepted span is discarded, so `<mark>` tags never nest and the HTML is always well formed.

Everything else is deliberately boring: `urllib` for HTTP (no `openai`, no `httpx`), builders instead of Jinja (no template syntax errors at 1 a.m.), and a single-pass regex fill so injected content is never re-substituted.

---

## Design notes

- **Two columns, one grid.** Each paragraph emits *two* grid children (the left article, the right aside), so the annotation sits on the same row as its paragraph without any JavaScript measuring heights. Section headers span both columns with `grid-column: 1 / -1`.
- **Print-friendly.** The print stylesheet drops the nav and legend, un-splits the grid, and keeps `break-inside: avoid` on paragraphs and notes — the report doubles as a submitted assignment.
- **Broad-compat CSS.** No `color-mix()`, no `:is()`, no flex `gap` for critical spacing; spacing uses margins so the page survives older engines (WeChat webviews, Chrome 83-era embedded browsers) without collapsing.
- **Fonts never block.** Lora + IBM Plex Sans + Noto Serif SC load asynchronously; offline, the CSS font stacks fall back to system serif/sans and the layout holds.

---

## Repository layout

```
paperlens/
├── src/paperlens/
│   ├── schema.py       # dataclasses + dimension/function enums, JSON round-trip
│   ├── extract.py      # PDF (PyMuPDF), Markdown and text extraction
│   ├── llm.py          # stdlib OpenAI-compatible client, presets, retries
│   ├── annotate.py     # prompts, batching, span location, overlap resolution, cache
│   ├── render.py       # HTML builders, page template, structural self-check
│   ├── cli.py          # build / demo / check
│   ├── templates/      # report.css, report.js (inlined into the output)
│   └── fixtures/       # demo_paper.md + demo_annotations.json
├── tests/              # unittest suite (stdlib only, offline)
├── tools/              # snapshot.py, check_drift.py, check_wheel.py
├── examples/           # demo-report.html and reference screenshots
└── docs/               # design.md, architecture.md
```

---

## Testing

```bash
make test        # python -m unittest discover -s tests -v
make check       # rebuild the demo and validate the HTML structure
make shot        # refresh examples/shot-*.png (needs Chrome or Edge)
python tools/check_drift.py --strict   # committed demo vs a fresh build
```

The suite covers schema round-tripping, span location (including the normalisation and truncation paths), overlap resolution, HTML structural validity, and the CLI end to end (`demo` → `check` → exit codes). No network access is required.

`tools/check_drift.py` compares everything after `<main>` in `examples/demo-report.html` against a fresh build, so the checked-in demo cannot quietly rot; the masthead timestamp is excluded. `tools/check_wheel.py` opens the built wheel and asserts the CSS, JS and fixtures are inside it.

---

## Limitations

- **Two-column PDFs with complex floats** can lose reading order. Text and Markdown input is always reliable; for ugly PDFs, convert to text first.
- **Translation and annotation quality track the model.** Larger models write noticeably better commentary on hedged, heavily-cited prose; a 7B local model will miss irony and concessive moves.
- **Figures and tables are not interpreted.** Equations survive as text only.
- **Long papers cost more.** One request per six paragraphs is a deliberate trade (better local coherence vs. more calls); `--batch-size` and `--cache-dir` are the knobs.
- **English→Chinese only** for now. The prompt layer is a single dict — other pairs are a small change (see `docs/design.md`).

---

## Roadmap

- [ ] `--dry-run` that writes the annotation JSON instead of HTML (edit it by hand, then re-render)
- [ ] Second target language (ja / de) behind `--target-lang`
- [ ] Figure/table captions as their own annotation blocks
- [ ] Optional static bundle (title page + per-paper nav) for a whole reading list
- [ ] Golden-file HTML snapshot tests

---

## License

MIT — see [LICENSE](LICENSE).

The bundled fixture paper (`src/paperlens/fixtures/demo_paper.md`) is written for this project and is fictional; its numbers exist to demonstrate formatting, not to report real findings.
