"""Embedding providers and vector helpers for policy retrieval."""

from __future__ import annotations

import hashlib
import json
import math
import re
import urllib.request
from array import array
from typing import Protocol

DEFAULT_EMBED_MODEL = "bge-m3"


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
    ) -> None:
        """Initialize the embedder.

        Args:
            base_url: Ollama base URL.
            model: Ollama embedding model name.
            dimensions: Expected vector dimension.
        """
        self.name = model
        self.base_url = base_url.rstrip("/")
        self.dimensions = dimensions

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Embed texts through Ollama.

        Args:
            texts: Texts to embed.

        Returns:
            Normalized vectors.

        Raises:
            RuntimeError: If Ollama returns a vector with the wrong dimension.
        """
        vectors: list[list[float]] = []
        for text in texts:
            request = urllib.request.Request(
                f"{self.base_url}/api/embeddings",
                data=json.dumps({"model": self.name, "prompt": text}).encode(),
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(request, timeout=60) as response:
                payload = json.load(response)
            vector = [float(value) for value in payload.get("embedding", [])]
            if len(vector) != self.dimensions:
                raise RuntimeError(
                    f"embedding dimension {len(vector)} != {self.dimensions}"
                )
            vectors.append(normalize(vector))
        return vectors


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
