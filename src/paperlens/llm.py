"""Minimal OpenAI-compatible chat client built on the standard library.

No `openai` package, no `httpx`: one POST with urllib, a retry loop, and a
JSON-mode helper. That keeps PaperLens installable with `pip install .` on a
locked-down machine, which matters more than saving thirty lines here.
"""

from __future__ import annotations

import json
import os
import random
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any

USER_AGENT = "paperlens/0.1 (+https://github.com/paperlens/paperlens)"


class LLMError(RuntimeError):
    """Raised when the upstream provider fails in a way retries cannot fix."""


@dataclass
class Provider:
    name: str
    base_url: str
    model: str
    api_key: str = ""
    timeout: float = 180.0
    max_retries: int = 3
    temperature: float = 0.2

    @property
    def endpoint(self) -> str:
        return self.base_url.rstrip("/") + "/chat/completions"


PRESETS: dict[str, tuple[str, str, str]] = {
    # name: (base_url, default_model, api key env var)
    "deepseek": ("https://api.deepseek.com/v1", "deepseek-chat", "DEEPSEEK_API_KEY"),
    "openai": ("https://api.openai.com/v1", "gpt-4o-mini", "OPENAI_API_KEY"),
    "moonshot": ("https://api.moonshot.cn/v1", "moonshot-v1-32k", "MOONSHOT_API_KEY"),
    "zhipu": ("https://open.bigmodel.cn/api/paas/v4", "glm-4-plus", "ZHIPU_API_KEY"),
    "ollama": ("http://localhost:11434/v1", "qwen2.5:14b-instruct", ""),
    "lmstudio": ("http://localhost:1234/v1", "local-model", ""),
}


def resolve_provider(
    name: str | None = None,
    model: str | None = None,
    base_url: str | None = None,
    api_key: str | None = None,
) -> Provider:
    """Resolve CLI flags into a concrete provider, with env-var fallbacks."""
    name = (name or os.environ.get("PAPERLENS_PROVIDER") or "deepseek").strip().lower()
    preset = PRESETS.get(name)
    if base_url is None and preset:
        base_url = preset[0]
    if base_url is None:
        raise LLMError(
            f"Unknown provider '{name}'. Pass --base-url, or pick one of: {', '.join(PRESETS)}"
        )
    resolved_key = api_key or os.environ.get("PAPERLENS_API_KEY") or ""
    if not resolved_key and preset and preset[2]:
        resolved_key = os.environ.get(preset[2], "")
    if model is None:
        model = preset[1] if preset else os.environ.get("PAPERLENS_MODEL", "")
    if not model:
        raise LLMError("No model given. Pass --model or set PAPERLENS_MODEL.")

    local = any(h in base_url for h in ("localhost", "127.0.0.1", "0.0.0.0"))
    if not resolved_key and not local:
        raise LLMError(
            f"{name} needs an API key. Set PAPERLENS_API_KEY (or {PRESETS.get(name, ('', '', 'PROVIDER_API_KEY'))[2]}), "
            "or run with --demo to render the bundled example offline."
        )
    return Provider(name=name, base_url=base_url, model=model, api_key=resolved_key)


class LLMClient:
    def __init__(self, provider: Provider) -> None:
        self.provider = provider
        self.calls = 0
        self.prompt_tokens = 0
        self.completion_tokens = 0

    # -- low level ---------------------------------------------------------
    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        json_mode: bool = False,
        max_tokens: int = 8000,
        temperature: float | None = None,
    ) -> str:
        payload: dict[str, Any] = {
            "model": self.provider.model,
            "messages": messages,
            "temperature": self.provider.temperature if temperature is None else temperature,
            "max_tokens": max_tokens,
            "stream": False,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        body = json.dumps(payload).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        }
        if self.provider.api_key:
            headers["Authorization"] = f"Bearer {self.provider.api_key}"

        last_error: Exception | None = None
        for attempt in range(1, self.provider.max_retries + 1):
            request = urllib.request.Request(
                self.provider.endpoint, data=body, headers=headers, method="POST"
            )
            try:
                with urllib.request.urlopen(request, timeout=self.provider.timeout) as resp:
                    raw = resp.read().decode("utf-8", errors="replace")
                self.calls += 1
                data = json.loads(raw)
                self._account(data.get("usage") or {})
                return data["choices"][0]["message"]["content"] or ""
            except urllib.error.HTTPError as exc:  # 4xx/5xx
                detail = exc.read().decode("utf-8", errors="replace")[:600]
                last_error = LLMError(f"HTTP {exc.code} from {self.provider.name}: {detail}")
                if exc.code in (400, 401, 403, 404, 422):
                    raise last_error from exc
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, KeyError) as exc:
                last_error = exc
            if attempt < self.provider.max_retries:
                time.sleep(min(2 ** attempt + random.random(), 20))
        raise LLMError(f"{self.provider.name} unavailable after {self.provider.max_retries} attempts: {last_error}")

    def chat_json(self, messages: list[dict[str, str]], **kwargs: Any) -> dict[str, Any]:
        text = self.chat(messages, json_mode=True, **kwargs)
        return parse_json_loose(text)

    # -- bookkeeping -------------------------------------------------------
    def _account(self, usage: dict[str, Any]) -> None:
        self.prompt_tokens += int(usage.get("prompt_tokens") or 0)
        self.completion_tokens += int(usage.get("completion_tokens") or 0)


def parse_json_loose(text: str) -> dict[str, Any]:
    """Providers occasionally wrap JSON in prose or a fenced block."""
    text = (text or "").strip()
    if text.startswith("```"):
        text = text.split("```", 2)[1] if text.count("```") >= 2 else text.strip("`")
        text = re.sub(r"^(json|JSON)\s*", "", text.strip())
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start >= 0 and end > start:
            return json.loads(text[start : end + 1])
        raise
