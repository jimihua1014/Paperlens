#!/usr/bin/env python3
"""Refresh the reference screenshots in examples/.

Renders the generated report with a headless Chromium browser, then crops the
argument-outline block out of the tall capture.

    python tools/snapshot.py                      # desktop + outline + mobile
    python tools/snapshot.py --only mobile
    python tools/snapshot.py --chrome "C:/Program Files/Google/Chrome/Application/chrome.exe"

Two things bite here, both handled below:

* A second Chromium launched against an existing profile exits 0 and writes
  nothing, so every shot gets a throwaway --user-data-dir.
* Some Chromium builds ship a broken `--headless` (Edge 158 on Windows exits
  silently). Candidates are therefore probed in order and the first one that
  actually produces a PNG wins.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPORT = ROOT / "examples" / "demo-report.html"
OUT = ROOT / "examples"

# name -> (width, height)
SHOTS = {
    "desktop": (1440, 1900),
    "full": (1440, 7000),
    "mobile": (390, 2400),
}


def candidates() -> list[str]:
    """Chromium-family browsers, best guess first."""
    found: list[str] = []
    local = os.environ.get("LOCALAPPDATA", "")
    roaming = os.environ.get("APPDATA", "")
    for root in (local, roaming):
        if root:
            found.append(os.path.join(root, "Google", "Chrome", "Application", "chrome.exe"))
    found += [
        r"C:/Program Files/Google/Chrome/Application/chrome.exe",
        r"C:/Program Files (x86)/Google/Chrome/Application/chrome.exe",
        r"C:/Program Files/Microsoft/Edge/Application/msedge.exe",
        r"C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/usr/bin/google-chrome",
        "/usr/bin/google-chrome-stable",
        "/usr/bin/chromium",
        "/usr/bin/chromium-browser",
    ]
    for name in ("chrome", "chromium", "msedge"):
        path = shutil.which(name)
        if path:
            found.append(path)
    seen: set[str] = set()
    unique: list[str] = []
    for path in found:
        key = os.path.normcase(os.path.abspath(path)) if os.path.exists(path) else path
        if path in seen or not os.path.exists(path):
            continue
        seen.add(path)
        unique.append(path)
    return unique


def capture(chrome: str, name: str, width: int, height: int) -> Path | None:
    """Render one screenshot; returns None if this browser produced nothing."""
    target = OUT / f"shot-{name}.png"
    target.unlink(missing_ok=True)
    with tempfile.TemporaryDirectory(prefix="paperlens-shot-") as profile:
        cmd = [
            chrome,
            "--headless=new",
            "--disable-gpu",
            "--no-first-run",
            "--no-default-browser-check",
            f"--user-data-dir={profile}",
            "--hide-scrollbars",
            f"--window-size={width},{height}",
            "--force-device-scale-factor=1",
            f"--screenshot={target}",
            "--virtual-time-budget=5000",
            REPORT.resolve().as_uri(),
        ]
        try:
            subprocess.run(
                cmd,
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=120,
            )
        except subprocess.TimeoutExpired:
            return None
    return target if target.exists() else None


def pick_browser(explicit: str | None) -> str:
    pool = [explicit] if explicit else candidates()
    if not pool:
        sys.exit("No Chromium-family browser found. Pass --chrome /path/to/chrome")
    for path in pool:
        probe = capture(path, "probe", 400, 300)
        if probe is None:
            print(f"  skip     {path} (no screenshot)")
            continue
        probe.unlink(missing_ok=True)
        return path
    sys.exit("Every candidate browser failed to render. Pass a working --chrome.")


def crop_outline(full: Path) -> None:
    """Cut the bottom argument-outline block out of the tall capture."""
    try:
        from PIL import Image
    except ImportError:  # pragma: no cover - optional convenience
        print("  outline  skipped (pip install pillow to crop)")
        return

    image = Image.open(full).convert("RGB")
    width, height = image.size
    pixels = image.load()
    bottom = height - 1
    while bottom > height // 3:
        row = [pixels[x, bottom] for x in range(60, width - 60, 5)]
        if any(r < 180 or g < 180 or b < 180 for r, g, b in row):
            break
        bottom -= 1
    target = OUT / "shot-outline.png"
    image.crop((0, max(0, bottom - 1500), width, bottom + 40)).save(target)
    print(f"  outline  {target.relative_to(ROOT)}  {target.stat().st_size // 1024} KB")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Refresh examples/shot-*.png")
    parser.add_argument("--only", choices=sorted(SHOTS), action="append")
    parser.add_argument("--chrome", default=None, help="explicit browser path")
    parser.add_argument(
        "--keep-full",
        action="store_true",
        help="keep the tall intermediate capture (examples/shot-full.png)",
    )
    args = parser.parse_args(argv)

    if not REPORT.exists():
        sys.exit(f"missing {REPORT} — run `make demo` first")

    wanted = args.only or list(SHOTS)
    chrome = pick_browser(args.chrome)
    print(f"  browser  {chrome}")

    made: dict[str, Path] = {}
    for name in wanted:
        width, height = SHOTS[name]
        shot = capture(chrome, name, width, height)
        if shot is None:
            sys.exit(f"{name}: browser produced no screenshot")
        made[name] = shot
        print(f"  {name:<8} {shot.relative_to(ROOT)}  {shot.stat().st_size // 1024} KB")

    if "full" in made:
        crop_outline(made["full"])
        if not args.keep_full:
            made["full"].unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
