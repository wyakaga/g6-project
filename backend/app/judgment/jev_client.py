from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from typing import Protocol

from app.llm.client import LlmCache, LlmError
from app.observability.tracing import record_llm_input, record_llm_output, trace_text

DEFAULT_JEV_MODEL = "jev-1.14.0"
DEFAULT_JEV_URL = "https://api.typesafe.ai/v1/systemone"


@dataclass(frozen=True)
class Question:
    key: str
    instructions: str
    criteria: dict[str, str]


@dataclass(frozen=True)
class Answer:
    choice: str
    confidence: float
    probabilities: dict[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class Judgment:
    answers: dict[str, Answer]
    model: str
    tokens_in: int = 0
    tokens_out: int = 0
    cached: bool = False


class Judge(Protocol):
    model: str

    def judge(self, state: str, questions: list[Question]) -> Judgment: ...


def parse_answer(raw) -> Answer | None:
    if not isinstance(raw, dict) or "choice" not in raw:
        return None
    try:
        confidence = max(0.0, min(1.0, float(raw.get("confidence", 0))))
    except (TypeError, ValueError):
        confidence = 0.0
    probabilities = raw.get("probabilities")
    if not isinstance(probabilities, dict):
        probabilities = {}
    clean = {}
    for label, value in probabilities.items():
        try:
            clean[str(label)] = float(value)
        except (TypeError, ValueError):
            continue
    return Answer(choice=str(raw["choice"]), confidence=confidence, probabilities=clean)


def parse_judgment(data: dict, model: str) -> Judgment:
    answers = data.get("answers")
    if not isinstance(answers, dict):
        raise LlmError("Jev response has no answers")
    parsed = {
        k: a
        for k, a in ((k, parse_answer(v)) for k, v in answers.items())
        if a is not None
    }
    usage = data.get("usage") or {}
    return Judgment(
        answers=parsed,
        model=data.get("model", model),
        tokens_in=usage.get("input_tokens", 0),
        tokens_out=usage.get("output_tokens", 0),
    )


class JevClient:
    def __init__(
        self,
        api_key: str,
        model: str = DEFAULT_JEV_MODEL,
        url: str = DEFAULT_JEV_URL,
        timeout: float = 60,
        retries: int = 2,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.url = url.rstrip("/")
        self.timeout = timeout
        self.retries = retries

    @classmethod
    def from_env(cls) -> JevClient | None:
        """Build a Jev client from g6 settings.

        Returns:
            Configured client, or None when no Jev key is available.
        """
        from app.config import settings as g6

        key = os.environ.get("JEV_API_KEY") or g6.jev_api_key
        if not key:
            return None
        model = os.environ.get("JEV_MODEL") or g6.jev_model
        url = os.environ.get("JEV_URL") or g6.jev_url or DEFAULT_JEV_URL
        return cls(key, model, url)

    def judge(self, state: str, questions: list[Question]) -> Judgment:
        body = {
            "model": self.model,
            "state": state,
            "questions": {
                q.key: {
                    "type": "choice",
                    "instructions": q.instructions,
                    "criteria": q.criteria,
                }
                for q in questions
            },
        }
        request = urllib.request.Request(
            self.url,
            data=json.dumps(body, ensure_ascii=False).encode(),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
        )
        last_error: Exception | None = None
        for attempt in range(self.retries + 1):
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    data = json.load(response)
                break
            except urllib.error.HTTPError as error:
                last_error = error
                if error.code < 500 and error.code != 429:
                    raise LlmError(
                        f"Jev HTTP {error.code}: {error.read().decode()[:200]}"
                    ) from error
            except (urllib.error.URLError, TimeoutError) as error:
                last_error = error
            time.sleep(2 * (attempt + 1))
        else:
            raise LlmError(
                f"Jev unreachable: {type(last_error).__name__}: {last_error}"
            )
        return parse_judgment(data, self.model)


class FallbackJudge:
    def __init__(self, primary: Judge, fallback: Judge) -> None:
        self.primary = primary
        self.fallback = fallback
        self.model = primary.model

    def judge(self, state: str, questions: list[Question]) -> Judgment:
        try:
            return self.primary.judge(state, questions)
        except LlmError:
            return self.fallback.judge(state, questions)


class CachedJudge:
    def __init__(self, judge: Judge, cache: LlmCache) -> None:
        self.inner = judge
        self.model = judge.model
        self.cache = cache
        self.hits = 0
        self.misses = 0

    def judge(self, state: str, questions: list[Question]) -> Judgment:
        payload = json.dumps(
            {
                "model": self.model,
                "state": state,
                "questions": [asdict(q) for q in questions],
            },
            sort_keys=True,
            ensure_ascii=False,
        )
        key = "jev:" + hashlib.sha256(payload.encode()).hexdigest()
        cached = self.cache.load_llm(key)
        if cached is not None:
            self.hits += 1
            answers = {k: Answer(**v) for k, v in json.loads(cached).items()}
            return Judgment(answers=answers, model=self.model, cached=True)
        result = self.inner.judge(state, questions)
        if all(q.key in result.answers for q in questions):
            self.cache.save_llm(
                key,
                result.model,
                json.dumps(
                    {k: asdict(a) for k, a in result.answers.items()},
                    ensure_ascii=False,
                ),
            )
        self.misses += 1
        return result


def traced_judge(
    px, name: str, judge: Judge, state: str, questions: list[Question]
) -> Judgment:
    with px.llm_call(
        name, judge.model, **{"ctb.actor": "jev", "ctb.n_questions": len(questions)}
    ) as span:
        request = {
            "state": state,
            "questions": {
                q.key: {
                    "type": "choice",
                    "instructions": q.instructions,
                    "criteria": q.criteria,
                }
                for q in questions
            },
        }
        record_llm_input(
            span, [{"role": "user", "content": trace_text(request)}], model=judge.model
        )
        span.set_attribute("input.value", trace_text(request))
        result = judge.judge(state, questions)
        record_llm_output(
            span,
            trace_text({k: asdict(a) for k, a in result.answers.items()}),
            "application/json",
        )
        span.set_attribute("llm.token_count.prompt", result.tokens_in)
        span.set_attribute("llm.token_count.completion", result.tokens_out)
        span.set_attribute(
            "llm.token_count.total", result.tokens_in + result.tokens_out
        )
        span.set_attribute("ctb.cache_hit", result.cached)
        for key, answer in result.answers.items():
            span.set_attribute(
                f"ctb.judgment.{key}", f"{answer.choice} ({answer.confidence:.2f})"
            )
        return result
