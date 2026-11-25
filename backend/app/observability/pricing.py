from __future__ import annotations

import json
import re
import threading
import time
import urllib.request
from dataclasses import dataclass

from app.engine_settings import Settings, phoenix_headers

CACHE_SECONDS = 600
RETRY_SECONDS = 60
QUERY = "{ generativeModels(first: 1000) { edges { node { name namePattern kind tokenPrices { tokenType costPerMillionTokens } } } } }"


@dataclass(frozen=True)
class ModelPrice:
    name: str
    pattern: str
    custom: bool
    input: float
    output: float
    cache_read: float | None


_lock = threading.Lock()
_cache: dict[str, tuple[float, list[ModelPrice]]] = {}


def fetch_prices(settings: Settings) -> list[ModelPrice]:
    """Read per-model token prices from the Phoenix GraphQL API.

    Args:
        settings: Engine settings carrying the Phoenix endpoint and credentials.

    Returns:
        Every model Phoenix knows a price for.
    """
    base = settings.phoenix_endpoint.removesuffix("/v1/traces").rstrip("/")
    headers = {
        k: v for k, v in phoenix_headers(settings).items() if k != "x-project-name"
    }
    headers["Content-Type"] = "application/json"
    request = urllib.request.Request(
        base + "/graphql",
        data=json.dumps({"query": QUERY}).encode(),
        headers=headers,
    )
    with urllib.request.urlopen(request, timeout=5) as response:  # noqa: S310 (operator URL)
        data = json.load(response)
    prices = []
    for edge in ((data.get("data") or {}).get("generativeModels") or {}).get(
        "edges", []
    ):
        node = edge.get("node") or {}
        table = {
            p["tokenType"]: float(p["costPerMillionTokens"])
            for p in node.get("tokenPrices") or []
        }
        if "input" not in table and "output" not in table:
            continue
        prices.append(
            ModelPrice(
                node.get("name", ""),
                node.get("namePattern") or re.escape(node.get("name", "")),
                node.get("kind") != "BUILT_IN",
                table.get("input", 0.0),
                table.get("output", 0.0),
                table.get("cache_read"),
            )
        )
    return prices


def phoenix_prices(settings: Settings) -> list[ModelPrice]:
    """Return cached Phoenix prices, refreshing them every ten minutes.

    Args:
        settings: Engine settings carrying the Phoenix endpoint.

    Returns:
        Known model prices; the previous list when a refresh fails.
    """
    key = settings.phoenix_endpoint
    now = time.monotonic()
    with _lock:
        cached = _cache.get(key)
        if cached and cached[0] > now:
            return cached[1]
    try:
        prices = fetch_prices(settings)
        expires = now + CACHE_SECONDS
    except Exception:
        prices = cached[1] if cached else []
        expires = now + RETRY_SECONDS
    with _lock:
        _cache[key] = (expires, prices)
    return prices


def price_for(model: str, prices: list[ModelPrice]) -> ModelPrice | None:
    """Find the price entry for a model name, exact first then pattern match.

    Args:
        model: The model name recorded on the span.
        prices: Candidate prices from Phoenix.

    Returns:
        The matching price, or None when the model has no price.
    """
    if not model:
        return None
    ordered = sorted(prices, key=lambda p: (not p.custom, -len(p.pattern)))
    for matcher in (re.fullmatch, re.search):
        for price in ordered:
            try:
                if matcher(price.pattern, model):
                    return price
            except re.error:
                continue
    return None


def span_cost(
    tokens_in: int, tokens_cached: int, tokens_out: int, price: ModelPrice
) -> float:
    """Price one LLM span, splitting cached prompt tokens.

    Args:
        tokens_in: Prompt tokens reported by the model.
        tokens_cached: Prompt tokens served from cache.
        tokens_out: Completion tokens.
        price: The model's price table.

    Returns:
        Cost in USD.
    """
    cache_price = price.cache_read if price.cache_read is not None else price.input
    fresh = max(0, tokens_in - tokens_cached)
    return (
        fresh * price.input + tokens_cached * cache_price + tokens_out * price.output
    ) / 1_000_000
