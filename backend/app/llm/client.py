from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Protocol

from app.observability.tracing import record_llm_input, record_llm_output

DEFAULT_MODEL = "deepseek-v4.1-flash"
DEFAULT_BASE_URL = "https://api.deepseek.com/v1"


@dataclass(frozen=True)
class LlmResult:
    text: str
    model: str
    tokens_in: int = 0
    tokens_cached: int = 0
    tokens_out: int = 0
    truncated: bool = False
    cache_hit: bool = False


class LlmClient(Protocol):
    model: str

    def complete(
        self, messages: list[dict], *, max_tokens: int = 2000, json_mode: bool = False
    ) -> LlmResult: ...


class LlmError(RuntimeError):
    pass


def retry_after(error: urllib.error.HTTPError, fallback: float) -> float:
    try:
        return min(120.0, max(fallback, float(error.headers.get("Retry-After"))))
    except (TypeError, ValueError, AttributeError):
        return fallback


class OllamaClient:
    def __init__(
        self,
        api_key: str,
        model: str = DEFAULT_MODEL,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = 180,
        retries: int = 5,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.retries = retries

    @classmethod
    def from_env(cls) -> OllamaClient | None:
        """Build a client from g6 settings, falling back to engine variables.

        Returns:
            Configured client, or None when no API key is available.
        """
        from app.config import settings as g6

        key = (
            os.environ.get("OLLAMA_API_KEY") or g6.deepseek_api_key or g6.netra_api_key
        )
        if not key:
            return None
        base_url = (
            os.environ.get("LLM_BASE_URL") or g6.deepseek_base_url or g6.netra_base_url
        )
        model = os.environ.get("LLM_MODEL") or g6.deepseek_model
        return cls(key, model, base_url)

    def complete(
        self, messages: list[dict], *, max_tokens: int = 2000, json_mode: bool = False
    ) -> LlmResult:
        body: dict = {
            "model": self.model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": 0,
        }
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(body).encode(),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
        )
        last_error: Exception | None = None
        for attempt in range(self.retries + 1):
            wait = min(60.0, 3.0 * 2**attempt)
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    data = json.load(response)
                break
            except urllib.error.HTTPError as error:
                last_error = error
                if error.code < 500 and error.code != 429:
                    raise LlmError(
                        f"LLM HTTP {error.code}: {error.read().decode()[:200]}"
                    ) from error
                wait = retry_after(error, wait)
            except (urllib.error.URLError, TimeoutError) as error:
                last_error = error
            if attempt < self.retries:
                time.sleep(wait)
        else:
            raise LlmError(
                f"LLM unreachable: {type(last_error).__name__}: {last_error}"
            )

        choice = data["choices"][0]
        usage = data.get("usage") or {}
        cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0
        return LlmResult(
            text=(choice["message"].get("content") or "").strip(),
            model=data.get("model", self.model),
            tokens_in=usage.get("prompt_tokens", 0),
            tokens_cached=cached,
            tokens_out=usage.get("completion_tokens", 0),
            truncated=choice.get("finish_reason") == "length",
        )


class LlmCache(Protocol):
    def load_llm(self, key: str) -> str | None: ...

    def save_llm(self, key: str, model: str, text: str) -> None: ...


class CachedLlmClient:
    """Cache LLM answers together with the usage that produced them.

    A cache hit still reports the original token counts (the prompt tokens are
    reported as cache reads) so trace pages and cost summaries stay honest
    instead of showing zero tokens for a call that clearly ran an LLM.
    """

    def __init__(self, client: LlmClient, cache: LlmCache) -> None:
        self.client = client
        self.model = client.model
        self.cache = cache
        self.hits = 0
        self.misses = 0

    @staticmethod
    def unpack(raw: str) -> LlmResult | None:
        """Read a cached entry, tolerating entries saved as plain text."""
        try:
            data = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return None
        if not isinstance(data, dict) or not isinstance(data.get("t"), str):
            return None
        try:
            return LlmResult(
                text=data["t"],
                model=str(data.get("m") or ""),
                tokens_in=int(data.get("i") or 0),
                tokens_cached=int(data.get("c") or 0),
                tokens_out=int(data.get("o") or 0),
            )
        except (TypeError, ValueError):
            return None

    def complete(
        self, messages: list[dict], *, max_tokens: int = 2000, json_mode: bool = False
    ) -> LlmResult:
        payload = json.dumps(
            {"model": self.model, "messages": messages, "json": json_mode},
            sort_keys=True,
        )
        key = hashlib.sha256(payload.encode()).hexdigest()
        cached = self.cache.load_llm(key)
        if cached is not None:
            self.hits += 1
            stored = self.unpack(cached)
            if stored is not None:
                return LlmResult(
                    text=stored.text,
                    model=stored.model or self.model,
                    tokens_in=stored.tokens_in,
                    tokens_cached=stored.tokens_in or stored.tokens_cached,
                    tokens_out=stored.tokens_out,
                    cache_hit=True,
                )
            return LlmResult(text=cached, model=self.model, cache_hit=True)
        result = self.client.complete(
            messages, max_tokens=max_tokens, json_mode=json_mode
        )
        if result.text and not result.truncated:
            self.cache.save_llm(
                key,
                result.model,
                json.dumps(
                    {
                        "t": result.text,
                        "m": result.model,
                        "i": result.tokens_in,
                        "c": result.tokens_cached,
                        "o": result.tokens_out,
                    },
                    ensure_ascii=False,
                ),
            )
        self.misses += 1
        return result


def image_part(image: bytes, mime: str = "image/png") -> dict:
    return {
        "type": "image_url",
        "image_url": {"url": f"data:{mime};base64,{base64.b64encode(image).decode()}"},
    }


def traced_complete(
    px, name: str, client: LlmClient, messages: list[dict], **kwargs
) -> LlmResult:
    with px.llm_call(name, client.model) as span:
        record_llm_input(span, messages, model=client.model, temperature=0, **kwargs)
        result = client.complete(messages, **kwargs)
        record_llm_output(
            span,
            result.text,
            "application/json" if kwargs.get("json_mode") else "text/plain",
        )
        span.set_attribute("ctb.truncated", result.truncated)
        span.set_attribute(
            "ctb.cache_hit",
            result.cache_hit
            or (result.tokens_in == 0 and result.tokens_out == 0),
        )
        span.set_attribute("llm.token_count.prompt", result.tokens_in)
        span.set_attribute(
            "llm.token_count.prompt_details.cache_read", result.tokens_cached
        )
        span.set_attribute("llm.token_count.completion", result.tokens_out)
        span.set_attribute(
            "llm.token_count.total", result.tokens_in + result.tokens_out
        )
        return result


def parse_json(text: str):
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"(\{.*\}|\[.*\])", cleaned, flags=re.DOTALL)
        if not match:
            raise
        return json.loads(match[1])
