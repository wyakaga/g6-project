from __future__ import annotations

from datetime import date

import pytest

from app.chatbot.nodes.catat import lainnya
from app.chatbot.runner import ask
from app.eval.fixtures import build_eval_store
from app.rag.embedder import HashingEmbedder
from tests.engine.ingestion.conftest import px  # noqa: F401

TODAY = date(2026, 1, 20)


@pytest.fixture
def eval_store():
    store = build_eval_store(embedder=HashingEmbedder())
    yield store
    store.close()


def test_hitung_exposes_retrieved_context(px, eval_store):
    out = ask(
        "Berapa laba bersih periode Januari 2026?",
        px=px,
        store=eval_store,
        llm=None,
        today=TODAY,
    )
    assert out["intent"] == "hitung"
    rc = out.get("retrieved_context")
    assert rc and len(rc) >= 1
    assert rc[0]["source_type"] == "query_facts"
    assert "net_profit" in rc[0]["content"]
    assert rc[0]["metadata"]["query_id"] == "laba_rugi"


def test_hitung_error_exposes_retrieved_context(px, eval_store):
    out = ask(
        "Berapa laba bersih periode Desember 2030?",
        px=px,
        store=eval_store,
        llm=None,
        today=TODAY,
    )
    assert out["intent"] == "hitung"
    rc = out.get("retrieved_context")
    assert rc and len(rc) >= 1
    assert rc[0]["source_type"] == "query_error"
    assert "belum ada tutup buku" in rc[0]["content"]


def test_cari_exposes_retrieved_context_and_citation_excerpt(px, eval_store):
    out = ask(
        "Biaya admin bank masuk kategori apa menurut SOP?",
        px=px,
        store=eval_store,
        llm=None,
        embedder=HashingEmbedder(),
        today=TODAY,
    )
    assert out["intent"] == "cari"
    assert out["citations"]
    assert all("excerpt" in c and len(c["excerpt"]) > 0 for c in out["citations"])

    rc = out.get("retrieved_context")
    assert rc and len(rc) >= 1
    assert rc[0]["source_type"] == "policy_chunk"
    assert "Biaya Admin Bank" in rc[0]["content"]


def test_catat_valid_exposes_retrieved_context(px, eval_store):
    out = ask(
        "Beli kardus kemasan 175rb tanggal 18/01/2026",
        px=px,
        store=eval_store,
        llm=None,
        today=TODAY,
    )
    assert out["intent"] == "catat"
    rc = out.get("retrieved_context")
    assert rc and len(rc) == 2
    types = {r["source_type"] for r in rc}
    assert "parsed_entry" in types and "duplicate_check" in types


def test_catat_invalid_exposes_retrieved_context(px, eval_store):
    out = ask(
        "Catat beli tepung beras hari ini",
        px=px,
        store=eval_store,
        llm=None,
        today=TODAY,
    )
    assert out["intent"] in ("catat", "cari")
    if out["intent"] == "catat":
        rc = out.get("retrieved_context")
        assert rc and len(rc) >= 1
        assert rc[0]["source_type"] == "parsed_entry"
        assert rc[0]["metadata"]["valid"] is False


def test_lainnya_exposes_retrieved_context():
    out = lainnya({"message": "Selamat pagi, apa kabar?"}, None)
    rc = out.get("retrieved_context")
    assert rc and len(rc) >= 1
    assert rc[0]["source_type"] == "capability_menu"
