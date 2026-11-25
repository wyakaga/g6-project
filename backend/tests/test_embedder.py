from __future__ import annotations

import json
import urllib.error
from unittest.mock import MagicMock, patch

import pytest

from app.rag.embedder import (
    EmbedderError,
    FallbackEmbedder,
    HashingEmbedder,
    OllamaEmbedder,
    OpenAICompatibleEmbedder,
    embed_texts,
)


def fake_response(data: dict) -> MagicMock:
    mock = MagicMock()
    mock.read.return_value = json.dumps(data).encode()
    mock.__enter__.return_value = mock
    mock.__exit__.return_value = None
    return mock


def test_openai_compatible_embedder_success():
    embedder = OpenAICompatibleEmbedder(
        api_key="test-key",
        model="text-embedding-3-small",
        base_url="https://api.example.com/v1",
        dimensions=3,
    )
    assert embedder.name == "api:text-embedding-3-small"

    mock_resp = fake_response(
        {
            "data": [
                {"index": 1, "embedding": [0.0, 3.0, 4.0]},
                {"index": 0, "embedding": [1.0, 0.0, 0.0]},
            ]
        }
    )

    with patch("urllib.request.urlopen", return_value=mock_resp) as mock_urlopen:
        vectors = embedder.embed(["hello", "world"])
        assert len(vectors) == 2
        # First vector was index 0
        assert vectors[0] == [1.0, 0.0, 0.0]
        # Second vector was index 1, normalized [0, 3/5, 4/5]
        assert vectors[1] == [0.0, 0.6, 0.8]

        call_req = mock_urlopen.call_args[0][0]
        assert call_req.get_header("Authorization") == "Bearer test-key"
        body = json.loads(call_req.data.decode())
        assert body["model"] == "text-embedding-3-small"
        assert body["dimensions"] == 3


def test_openai_compatible_embedder_dimension_mismatch():
    embedder = OpenAICompatibleEmbedder(
        api_key="test-key",
        model="test-model",
        base_url="https://api.example.com/v1",
        dimensions=4,
    )
    mock_resp = fake_response({"data": [{"index": 0, "embedding": [1.0, 2.0, 3.0]}]})
    with (
        patch("urllib.request.urlopen", return_value=mock_resp),
        pytest.raises(EmbedderError, match="embedding dimension"),
    ):
        embedder.embed(["test"])


def test_openai_compatible_embedder_http_error():
    embedder = OpenAICompatibleEmbedder(
        api_key="test-key",
        model="test-model",
        base_url="https://api.example.com/v1",
    )
    with (
        patch(
            "urllib.request.urlopen",
            side_effect=urllib.error.URLError("Connection refused"),
        ),
        pytest.raises(EmbedderError, match="API embedder request failed"),
    ):
        embedder.embed(["test"])


def test_ollama_embedder_converts_to_embedder_error():
    embedder = OllamaEmbedder(base_url="http://localhost:11434")
    with (
        patch(
            "urllib.request.urlopen",
            side_effect=urllib.error.URLError("Connection refused"),
        ),
        pytest.raises(EmbedderError, match="Ollama embedding failed"),
    ):
        embedder.embed(["test"])


def test_fallback_embedder_switches_on_primary_failure():
    primary = MagicMock()
    primary.name = "primary-model"
    primary.embed.side_effect = EmbedderError("Ollama down")

    fallback = HashingEmbedder(dimensions=64)

    fb = FallbackEmbedder(primary=primary, fallback=fallback, cooldown=30.0)

    # 1. First call: primary fails -> fallback called -> cooldown activated
    vectors, model = fb.embed_with_model(["hello"])
    assert model == fallback.name
    assert len(vectors) == 1
    assert len(vectors[0]) == 64
    assert primary.embed.call_count == 1

    # 2. Second call during cooldown: primary is NOT called
    vectors2, model2 = fb.embed_with_model(["world"])
    assert model2 == fallback.name
    assert len(vectors2) == 1
    assert primary.embed.call_count == 1  # still 1


def test_fallback_embedder_raises_if_both_fail():
    primary = MagicMock()
    primary.name = "primary"
    primary.embed.side_effect = EmbedderError("primary down")

    fallback = MagicMock()
    fallback.name = "fallback"
    fallback.embed.side_effect = EmbedderError("fallback down")

    fb = FallbackEmbedder(primary=primary, fallback=fallback)
    with pytest.raises(EmbedderError, match="Both primary"):
        fb.embed(["hello"])


def test_embed_texts_helper():
    h = HashingEmbedder(dimensions=32)
    vecs, model = embed_texts(h, ["test"])
    assert model == "hashing-32"
    assert len(vecs[0]) == 32
