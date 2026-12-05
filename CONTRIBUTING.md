# Contributing to PaperLens

Thanks for looking. This project stays small on purpose, and most of the value
is in two places: the **prompt contract** (`annotate.py`) and the **rendering
contract** (`render.py` + `templates/`). Contributions that keep those two
honest are the most welcome.

## Setup

```bash
git clone https://github.com/jimihua1014/paperlens.git
cd paperlens
pip install -e ".[pdf,dev]"

make demo      # render the bundled fixture to examples/demo-report.html
make test      # 66 unit tests, no network
make check     # rebuild + validate the HTML structure
```

Python 3.9+. The core install must stay dependency-free — if a change needs a
third-party package, it belongs behind an optional extra.

## Before you open a PR

1. `make test` is green.
2. `make demo && make check` produces a report with **100% span match**.
3. If you touched `templates/report.css`, look at the page in a browser at
   1440px **and** 390px wide, and check the print preview. `make shot`
   refreshes `examples/shot-*.png` if you have Chrome or Edge installed.
4. If you touched prompts or the schema, update `docs/design.md` — the *why*
   lives there, and a behavioural change with no rationale ages badly.

## Ground rules

- **Offsets are never taken from the model.** New annotation fields may carry
  quoted text, never character indices. `locate_span` is the only thing allowed
  to compute offsets.
- **Degrade, don't crash.** An unknown paragraph function, a missing
  translation, a span that will not locate — all of these must leave a valid
  page behind. `check_html()` and `audit()` are where that discipline is
  enforced; add tests when you add a degradation path.
- **No template engine.** The builders are deliberately boring; a Jinja port
  would be rejected no matter how neat the syntax looks.
- **Broad browser support.** Avoid `color-mix()`, `:is()/:where()` and flex
  `gap` for anything load-bearing — the report is often opened in embedded
  webviews. Use the existing CSS variables instead.
- **Keep the fixture honest.** `src/paperlens/fixtures/` is a hand-written
  paper, not a real one. Do not replace it with copyrighted text; do keep its
  numbers self-consistent, because the screenshots in the README come from it.

## Reporting bugs

Include:

- the exact command,
- the provider + model (or `--demo`),
- `python -c "import paperlens; print(paperlens.__version__)"`,
- the relevant lines from the `self-check` / `audit` output,
- if the layout is at fault: window width, browser, and a screenshot.

For annotation-quality complaints (a missed concession, a clunky translation),
say which model produced it — those usually turn into prompt changes, and the
model matters.

## Ideas that would genuinely help

- A second target language behind a flag (the prompt layer is one dict).
- `--dry-run` that dumps the annotation JSON so humans can correct it before
  rendering.
- Golden-file HTML snapshot tests.
- Better PDF reading-order recovery for two-column layouts with floats.

Open an issue before starting anything large, so we can agree on the shape
first.
