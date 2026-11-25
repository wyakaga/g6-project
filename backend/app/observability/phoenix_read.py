from __future__ import annotations

import hashlib
import json
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime
from typing import Any

from app.engine_settings import Settings, phoenix_headers

TIMEOUT = 2.5
PAGE_LIMIT = 1000
MAX_SPANS = 5000
CACHE_SECONDS = 60

_lock = threading.Lock()
_cache: dict[tuple[str, str], tuple[float, list[dict[str, Any]]]] = {}


def trace_id_hex(run_id: str) -> str:
    """Return the deterministic Phoenix trace id for a run.

    Args:
        run_id: Engine run id.

    Returns:
        First 32 hex chars of sha256(run_id), matching tracing.trace_id_for.
    """
    return hashlib.sha256(run_id.encode()).hexdigest()[:32]


def phoenix_base(settings: Settings) -> str:
    """Return the Phoenix HTTP base URL without the OTLP suffix.

    Args:
        settings: Engine settings with the Phoenix endpoint.

    Returns:
        Base URL, or an empty string when Phoenix is not configured.
    """
    return settings.phoenix_endpoint.removesuffix("/v1/traces").rstrip("/")


def _duration_ms(started: str, ended: str) -> float:
    try:
        start = datetime.fromisoformat(started)
        end = datetime.fromisoformat(ended)
    except (TypeError, ValueError):
        return 0.0
    return round(max(0.0, (end - start).total_seconds() * 1000), 3)


def normalize_span(span: dict[str, Any], run_id: str) -> dict[str, Any]:
    """Convert one Phoenix REST span into the shape the read models expect.

    Args:
        span: Span object from GET /v1/projects/{project}/spans.
        run_id: Engine run id used as a fallback.

    Returns:
        Span dict shaped like the local spans table, tagged source="phoenix".
    """
    attrs = dict(span.get("attributes") or {})
    context = span.get("context") or {}
    started = str(span.get("start_time") or "")
    ended = str(span.get("end_time") or "")
    return {
        "span_id": str(context.get("span_id") or span.get("id") or ""),
        "trace_id": str(context.get("trace_id") or ""),
        "run_id": str(attrs.get("ctb.run_id") or run_id),
        "name": str(span.get("name") or ""),
        "kind": str(span.get("span_kind") or "").upper(),
        "started_at": started,
        "ended_at": ended,
        "duration_ms": _duration_ms(started, ended),
        "status": str(span.get("status_code") or "").lower(),
        "attributes": attrs,
        "source": "phoenix",
    }


def fetch_trace_spans(settings: Settings, run_id: str) -> list[dict[str, Any]]:
    """Read one run's spans from the Phoenix REST API.

    Args:
        settings: Engine settings with endpoint, project and auth.
        run_id: Engine run id (mapped to the deterministic trace id).

    Returns:
        Spans for that trace, or an empty list when Phoenix is off/unreachable.
    """
    base = phoenix_base(settings)
    if not base:
        return []
    project = urllib.parse.quote(settings.phoenix_project or "default")
    headers = {
        key: value
        for key, value in phoenix_headers(settings).items()
        if key != "x-project-name"
    }
    spans: list[dict[str, Any]] = []
    cursor: str | None = None
    while len(spans) < MAX_SPANS:
        params = {"trace_id": trace_id_hex(run_id), "limit": str(PAGE_LIMIT)}
        if cursor:
            params["cursor"] = cursor
        url = f"{base}/v1/projects/{project}/spans?{urllib.parse.urlencode(params)}"
        request = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT) as response:  # noqa: S310
                payload = json.load(response)
        except Exception:
            return []
        for span in payload.get("data") or []:
            if isinstance(span, dict):
                spans.append(normalize_span(span, run_id))
        cursor = payload.get("next_cursor")
        if not cursor:
            break
    return spans


def cached_trace_spans(settings: Settings, run_id: str) -> list[dict[str, Any]]:
    """Return Phoenix spans for a run, cached briefly to keep the page fast.

    Args:
        settings: Engine settings.
        run_id: Engine run id.

    Returns:
        Cached or freshly fetched spans; empty when Phoenix is unavailable.
    """
    key = (settings.phoenix_endpoint, run_id)
    now = time.monotonic()
    with _lock:
        hit = _cache.get(key)
        if hit and hit[0] > now:
            return hit[1]
    spans = fetch_trace_spans(settings, run_id)
    with _lock:
        _cache[key] = (now + CACHE_SECONDS, spans)
    return spans
