from __future__ import annotations

import os

from app.judgment.jev_client import (
    DEFAULT_JEV_URL,
    CachedJudge,
    FallbackJudge,
    JevClient,
    Judge,
)
from app.llm.client import CachedLlmClient, LlmCache, LlmClient, OllamaClient
from app.model_settings import ocr_engine, resolve
from app.rag.embedder import (
    Embedder,
    FallbackEmbedder,
    OllamaEmbedder,
    OpenAICompatibleEmbedder,
)


def build_llm(
    cache: LlmCache | None = None, enabled: bool = True, store=None
) -> LlmClient | None:
    """Build the language client from the Settings page, env, then defaults.

    Args:
        cache: LLM cache, usually the engine store.
        enabled: Whether the LLM layer is allowed at all.
        store: Store holding the saved model settings.

    Returns:
        A client, or None when the role is disabled or has no API key.
    """
    if not enabled:
        return None
    config = resolve(store if store is not None else cache, "llm")
    if not config.enabled or not config.api_key:
        return None
    client = OllamaClient(config.api_key, config.model, config.base_url)
    return CachedLlmClient(client, cache) if cache is not None else client


def build_judge(
    cache: LlmCache | None = None, enabled: bool = True, store=None
) -> Judge | None:
    """Build the typed-judgment client (Jev, optional Clef fallback).

    Args:
        cache: LLM cache, usually the engine store.
        enabled: Whether the judgment layer is allowed at all.
        store: Store holding the saved model settings.

    Returns:
        A judge, or None when the role is disabled or has no API key.
    """
    if not enabled:
        return None
    config = resolve(store if store is not None else cache, "jev")
    if not config.enabled or not config.api_key:
        return None
    jev = JevClient(config.api_key, config.model, config.base_url)
    judge: Judge = jev
    clef_model = os.environ.get("CLEF_MODEL")
    if clef_model:
        clef_key = os.environ.get("CLEF_API_KEY") or jev.api_key
        judge = FallbackJudge(
            jev,
            JevClient(
                clef_key, clef_model, os.environ.get("CLEF_URL") or DEFAULT_JEV_URL
            ),
        )
    return CachedJudge(judge, cache) if cache is not None else judge


def build_ocr(cache=None, llm=None, px=None, engine: str | None = None):
    """Build the OCR engine used by ingestion.

    Args:
        cache: OCR cache (the store) or None for an uncached engine.
        llm: Language/vision client, required for the vision engine.
        px: Phoenix tracer for the vision calls.
        engine: "vision" or "rapid"; defaults to the Settings page, then OCR_ENGINE.

    Returns:
        An OCR engine, cached when a store is given.
    """
    from app.ingestion.ocr import CachedOcrEngine, RapidOcrEngine
    from app.ingestion.vision_ocr import VisionOcrEngine

    engine = engine or ocr_engine(cache)
    if engine == "vision" and llm is not None:

        def factory():
            return VisionOcrEngine(llm, px)

        if cache is None:
            return factory()
        return CachedOcrEngine(
            factory, cache, namespace=f"vision:{llm.model}", workers=4
        )
    return (
        CachedOcrEngine(RapidOcrEngine, cache)
        if cache is not None
        else RapidOcrEngine()
    )


def build_embedder(enabled: bool = True) -> Embedder | None:
    """Build the policy embedder from g6 settings.

    Args:
        enabled: Whether embeddings are enabled.

    Returns:
        Configured embedder (Ollama, API, or Fallback), or None when disabled.
    """
    if not enabled:
        return None
    from app.config import settings as g6

    primary = (
        OllamaEmbedder(
            base_url=g6.ollama_base_url,
            model=g6.embed_model,
            dimensions=g6.embed_dim,
            timeout=g6.ollama_timeout,
        )
        if g6.ollama_base_url
        else None
    )

    api_fallback = (
        OpenAICompatibleEmbedder(
            api_key=g6.embed_api_key,
            model=g6.embed_api_model,
            base_url=g6.embed_api_base_url,
            dimensions=g6.embed_api_dim or None,
        )
        if g6.embed_api_key and g6.embed_api_base_url and g6.embed_api_model
        else None
    )

    if primary is not None and api_fallback is not None:
        return FallbackEmbedder(
            primary=primary,
            fallback=api_fallback,
            cooldown=g6.embed_fallback_cooldown,
        )
    return primary or api_fallback
