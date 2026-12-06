"""Regression tests for the annotation cache.

Two bugs are locked down here, both found while running the CLI against a mock
OpenAI-compatible endpoint:

* ``--no-cache`` did not disable the cache at all, because ``cache_dir=None``
  was interpreted as "use the default directory" inside ``Cache``.
* An empty answer was written to disk, so one malformed model response could be
  replayed forever and every later run produced a report with no highlights.
"""

import json
import re
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import _helpers  # noqa: F401  (inserts src/ on sys.path)

from paperlens.annotate import AnnotateOptions, Cache, annotate
from paperlens.extract import extract_text

PARA_ID_RE = re.compile(r'<paragraph id="([^"]+)"')


class StubClient:
    """Minimal stand-in for LLMClient: no network, deterministic answers."""

    def __init__(self, answer=None):
        self.provider = SimpleNamespace(name="stub", model="stub-model")
        self.calls = 0
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self._answer = answer

    def chat_json(self, messages, **kwargs):
        self.calls += 1
        text = messages[-1]["content"]
        if "skeleton" in text or "argument map" in text:
            return {
                "skeleton": [{"stage": "Thesis", "text": "t"}],
                "thesis": "one sentence",
                "strongest": "strong",
                "weakest": "weak",
            }
        if self._answer is not None:
            return self._answer
        ids = PARA_ID_RE.findall(text)
        return {
            "paragraphs": [
                {"id": pid, "zh": "译文", "spans": [], "note": {}} for pid in ids
            ]
        }


def make_extracted():
    return extract_text(_helpers.demo_paper_text(), source="demo")


def run(extracted, client, cache_dir, use_cache):
    return annotate(
        extracted,
        client,
        AnnotateOptions(cache_dir=cache_dir, use_cache=use_cache, verbose=False),
    )


class CacheTests(unittest.TestCase):
    def test_disabled_cache_does_no_io(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = Cache(Path(tmp), enabled=False)
            cache.set("key", {"paragraphs": [{"id": "p001"}]})
            self.assertEqual(list(Path(tmp).iterdir()), [])
            self.assertIsNone(cache.get("key"))
            self.assertIsNone(cache.dir)

    def test_enabled_cache_round_trips(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = Cache(Path(tmp), enabled=True)
            cache.set("key", {"paragraphs": [{"id": "p001"}]})
            self.assertEqual(cache.get("key"), {"paragraphs": [{"id": "p001"}]})
            self.assertEqual(cache.get("missing"), None)


class NoCacheOptionTests(unittest.TestCase):
    def test_no_cache_never_hits_disk(self):
        """--no-cache must keep calling the model even if a cache exists."""
        with tempfile.TemporaryDirectory() as tmp:
            # A populated cache directory that must be ignored.
            warm = Cache(Path(tmp), enabled=True)
            warm.set("irrelevant", {"paragraphs": [{"id": "p001", "zh": "stale"}]})

            extracted = make_extracted()
            first = StubClient()
            run(extracted, first, Path(tmp), use_cache=False)
            second = StubClient()
            run(extracted, second, Path(tmp), use_cache=False)

            self.assertGreater(first.calls, 1, "expected batch calls plus outline")
            self.assertEqual(
                first.calls,
                second.calls,
                "with use_cache=False the second run must not be served from cache",
            )
            self.assertEqual(
                len(list(Path(tmp).glob("*.json"))),
                1,
                "use_cache=False must not write new cache entries",
            )

    def test_cache_hit_on_second_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            extracted = make_extracted()
            first = StubClient()
            run(extracted, first, Path(tmp), use_cache=True)
            second = StubClient()
            run(extracted, second, Path(tmp), use_cache=True)
            self.assertGreater(first.calls, 1)
            self.assertEqual(
                second.calls, 1, "only the outline call should miss the cache"
            )

    def test_empty_answer_is_not_cached(self):
        with tempfile.TemporaryDirectory() as tmp:
            extracted = make_extracted()
            run(extracted, StubClient(answer={"paragraphs": []}), Path(tmp), True)
            self.assertEqual(
                list(Path(tmp).glob("*.json")),
                [],
                "an empty paragraph list must never be memoised",
            )


if __name__ == "__main__":
    unittest.main()
