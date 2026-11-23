from __future__ import annotations

import os

from app.rag.embedder import Embedder, OllamaEmbedder
from app.judgment.jev_client import DEFAULT_JEV_URL, CachedJudge, FallbackJudge, JevClient, Judge
from app.llm.client import CachedLlmClient, LlmCache, LlmClient, OllamaClient


def build_llm(cache: LlmCache | None = None, enabled: bool = True) -> LlmClient | None:
    if not enabled:
        return None
    client = OllamaClient.from_env()
    if client is None:
        return None
    return CachedLlmClient(client, cache) if cache is not None else client


def build_judge(cache: LlmCache | None = None, enabled: bool = True) -> Judge | None:
    if not enabled:
        return None
    jev = JevClient.from_env()
    if jev is None:
        return None
    judge: Judge = jev
    clef_model = os.environ.get("CLEF_MODEL")
    if clef_model:
        clef_key = os.environ.get("CLEF_API_KEY") or jev.api_key
        judge = FallbackJudge(jev, JevClient(clef_key, clef_model, os.environ.get("CLEF_URL") or DEFAULT_JEV_URL))
    return CachedJudge(judge, cache) if cache is not None else judge


def build_embedder(enabled: bool = True) -> Embedder | None:
    """Build the policy embedder from g6 settings.

    Args:
        enabled: Whether embeddings are enabled.

    Returns:
        Configured embedder, or None when disabled.
    """
    if not enabled:
        return None
    from app.config import settings as g6

    return OllamaEmbedder(
        base_url=g6.ollama_base_url,
        model=g6.embed_model,
        dimensions=g6.embed_dim,
    )
