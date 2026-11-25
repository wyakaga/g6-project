"""Embedding providers and vector helpers for policy retrieval."""

from __future__ import annotations

import hashlib
import json
import math
import re
import threading
import time
import urllib.error
import urllib.request
from array import array
from typing import Any, Protocol

DEFAULT_EMBED_MODEL = "bge-m3"


class EmbedderError(RuntimeError):
    """Raised when an embedding provider fails."""


class Embedder(Protocol):
    """Minimal embedding interface used by the ingestion and chat graphs."""

    name: str

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch of texts."""
        ...


def normalize(vector: list[float]) -> list[float]:
    """Normalize a vector to unit length.

    Args:
        vector: Input vector.

    Returns:
        Unit-length vector, or a zero vector for an empty input.
    """
    norm = math.sqrt(sum(value * value for value in vector)) or 1.0
    return [value / norm for value in vector]


class OllamaEmbedder:
    """bge-m3 embedder served by a local Ollama instance."""

    def __init__(
        self,
        base_url: str = "http://localhost:11434",
        model: str = DEFAULT_EMBED_MODEL,
        dimensions: int = 1024,
        timeout: float = 3.0,
    ) -> None:
        """Initialize the embedder.

        Args:
            base_url: Ollama base URL.
            model: Ollama embedding model name.
            dimensions: Expected vector dimension.
            timeout: HTTP request timeout in seconds.
        """
        self.name = model
        self.base_url = base_url.rstrip("/")
        self.dimensions = dimensions
        self.timeout = timeout

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Embed texts through Ollama.

        Args:
            texts: Texts to embed.

        Returns:
            Normalized vectors.

        Raises:
            EmbedderError: If Ollama fails, times out, or returns wrong dimension.
        """
        vectors: list[list[float]] = []
        for text in texts:
            request = urllib.request.Request(
                f"{self.base_url}/api/embeddings",
                data=json.dumps({"model": self.name, "prompt": text}).encode(),
                headers={"Content-Type": "application/json"},
            )
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    payload = json.load(response)
            except Exception as error:
                raise EmbedderError(f"Ollama embedding failed: {error}") from error

            vector = [float(value) for value in payload.get("embedding", [])]
            if len(vector) != self.dimensions:
                raise EmbedderError(
                    f"embedding dimension {len(vector)} != {self.dimensions}"
                )
            vectors.append(normalize(vector))
        return vectors


class OpenAICompatibleEmbedder:
    """Embedder targeting OpenAI-compatible /v1/embeddings endpoints."""

    def __init__(
        self,
        api_key: str,
        model: str,
        base_url: str,
        dimensions: int | None = None,
        timeout: float = 30.0,
    ) -> None:
        self.name = f"api:{model}"
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.dimensions = dimensions if dimensions and dimensions > 0 else None
        self.timeout = timeout

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        url = (
            f"{self.base_url}/embeddings"
            if not self.base_url.endswith("/embeddings")
            else self.base_url
        )
        body: dict[str, Any] = {"model": self.model, "input": texts}
        if self.dimensions is not None:
            body["dimensions"] = self.dimensions

        request = urllib.request.Request(
            url,
            data=json.dumps(body).encode(),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                payload = json.load(response)
        except Exception as error:
            raise EmbedderError(f"API embedder request failed: {error}") from error

        data = payload.get("data", [])
        if not data or not isinstance(data, list):
            raise EmbedderError("API embedder returned empty or invalid data payload")

        sorted_items = sorted(data, key=lambda item: item.get("index", 0))
        vectors: list[list[float]] = []
        for item in sorted_items:
            raw = [float(v) for v in item.get("embedding", [])]
            if self.dimensions is not None and len(raw) != self.dimensions:
                raise EmbedderError(
                    f"embedding dimension {len(raw)} != {self.dimensions}"
                )
            vectors.append(normalize(raw))
        return vectors


class FallbackEmbedder:
    """Tries primary embedder first, falling back to secondary on error with cooldown."""

    def __init__(
        self,
        primary: Embedder,
        fallback: Embedder,
        cooldown: float = 60.0,
    ) -> None:
        self.primary = primary
        self.fallback = fallback
        self.cooldown = cooldown
        self._cooldown_until: float = 0.0
        self._lock = threading.Lock()

    @property
    def name(self) -> str:
        with self._lock:
            if time.monotonic() < self._cooldown_until:
                return self.fallback.name
            return self.primary.name

    def embed_with_model(self, texts: list[str]) -> tuple[list[list[float]], str]:
        with self._lock:
            in_cooldown = time.monotonic() < self._cooldown_until

        if in_cooldown:
            return self.fallback.embed(texts), self.fallback.name

        try:
            return self.primary.embed(texts), self.primary.name
        except Exception as primary_error:
            with self._lock:
                self._cooldown_until = time.monotonic() + self.cooldown
            try:
                return self.fallback.embed(texts), self.fallback.name
            except Exception as fallback_error:
                raise EmbedderError(
                    f"Both primary ({primary_error}) and fallback ({fallback_error}) embedders failed"
                ) from fallback_error

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors, _ = self.embed_with_model(texts)
        return vectors


def embed_texts(embedder: Embedder, texts: list[str]) -> tuple[list[list[float]], str]:
    """Embed texts and return (vectors, embed_model_name)."""
    if hasattr(embedder, "embed_with_model"):
        return getattr(embedder, "embed_with_model")(texts)
    return embedder.embed(texts), getattr(embedder, "name", "unknown")


class HashingEmbedder:
    """Deterministic local embedder used by tests and offline runs."""

    def __init__(self, dimensions: int = 256) -> None:
        """Initialize the hashing embedder.

        Args:
            dimensions: Vector dimension.
        """
        self.name = f"hashing-{dimensions}"
        self.dimensions = dimensions

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Embed texts with character trigram hashing.

        Args:
            texts: Texts to embed.

        Returns:
            Normalized vectors.
        """
        vectors = []
        for text in texts:
            vector = [0.0] * self.dimensions
            for token in re.findall(r"\w+", text.lower()):
                padded = f" {token} "
                for index in range(len(padded) - 2):
                    digest = hashlib.md5(padded[index : index + 3].encode()).digest()
                    bucket = int.from_bytes(digest[:4], "little") % self.dimensions
                    vector[bucket] += 1.0
            vectors.append(normalize(vector))
        return vectors


def to_blob(vector: list[float]) -> bytes:
    """Serialize a vector to a compact byte string.

    Args:
        vector: Float vector.

    Returns:
        Little-endian float32 bytes.
    """
    return array("f", vector).tobytes()


def from_blob(blob: bytes) -> list[float]:
    """Deserialize a vector from a byte string.

    Args:
        blob: Little-endian float32 bytes.

    Returns:
        Float vector.
    """
    values = array("f")
    values.frombytes(blob)
    return list(values)


def cosine(left: list[float], right: list[float]) -> float:
    """Compute cosine similarity for two vectors.

    Args:
        left: First vector.
        right: Second vector.

    Returns:
        Dot product of the two vectors.
    """
    return sum(a * b for a, b in zip(left, right))
