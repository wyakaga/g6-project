from __future__ import annotations

from datetime import date

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from app.chatbot.nodes.classify import keyword_intent
from app.chatbot.parsing import parse_amounts, parse_date, parse_period
from app.chatbot.runner import ask
from app.ledger.repository import rows
from app.closing.runner import answer_review, pending_review, run_closing
from app.rag.embedder import HashingEmbedder
from tests.engine.closing.conftest import ingested, scripted_llm  # noqa: F401
from tests.engine.ingestion.conftest import FakeLlm, dataset, px  # noqa: F401

TODAY = date(2026, 1, 20)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("beli mocaf 25kg 325rb hari ini", [325_000]),
        ("bayar ongkir Rp 25.000", [25_000]),
        ("terima transfer 1,5jt dari reseller", [1_500_000]),
        ("beli kardus 20 buah 85rb tanggal 15/01/2026", [85_000]),
        ("bayar gaji 1.128.750 jam 10:30", [1_128_750]),
        ("beli tepung 3 kg", []),
    ],
)
def test_parse_amounts(text, expected):
    assert parse_amounts(text) == expected


def test_parse_date_and_period():
    assert parse_date("beli hari ini", TODAY) == TODAY
    assert parse_date("bayar kemarin", TODAY) == date(2026, 1, 19)
    assert parse_date("tanggal 15/01/2026", TODAY) == date(2026, 1, 15)
    assert parse_date("tgl 3 jan", TODAY) == date(2026, 1, 3)
    assert parse_period("laba januari 2026", TODAY) == "2026-01"
    assert parse_period("laba bulan lalu", TODAY) == "2025-12"
    assert parse_period("periode 2026-02", TODAY) == "2026-02"


def test_keyword_intent_without_llm():
    assert keyword_intent("beli mocaf 325rb hari ini")[0] == "catat"
    assert keyword_intent("berapa laba bersih?")[:2] == ("hitung", "laba_rugi")
    assert keyword_intent("5 pengeluaran terbesar")[:2] == (
        "hitung",
        "pengeluaran_terbesar",
    )
    assert keyword_intent("bunga masuk kategori apa?")[0] == "cari"


@pytest.fixture
def closed(px, ingested, scripted_llm, tmp_path):
    checkpointer = InMemorySaver()
    paused = run_closing(
        "2026-01",
        px=px,
        store=ingested,
        llm=scripted_llm,
        checkpointer=checkpointer,
        run_id="close-1",
        packet_dir=str(tmp_path),
    )
    answer_review(
        "close-1",
        {i["id"]: "Biaya-Operasional" for i in pending_review(paused)},
        px=px,
        store=ingested,
        checkpointer=checkpointer,
        llm=scripted_llm,
        packet_dir=str(tmp_path),
    )
    return ingested


def test_hitung_uses_closing_numbers(px, closed, scripted_llm):
    out = ask(
        "berapa laba bersih januari 2026?",
        px=px,
        store=closed,
        llm=scripted_llm,
        today=TODAY,
    )
    net = out["facts"]["net_profit"]
    assert out["intent"] == "hitung" and out["query_id"] == "laba_rugi"
    assert out["answer"] == f"Laba bersih Rp{net:,}.".replace(",", ".")


def test_hitung_number_gate_falls_back_to_template(px, closed):
    liar = FakeLlm(
        reply=lambda m: (
            '{"intent": "hitung", "query_id": "laba_rugi", "params": {}}'
            if "Pilah niat" in str(m[0]["content"])
            else "Laba bersih Rp999.999.999."
        )
    )
    out = ask(
        "berapa laba bersih januari 2026?", px=px, store=closed, llm=liar, today=TODAY
    )
    assert "999.999.999" not in out["answer"]
    assert "number_gate_fallback" in {i["code"] for i in out["issues"]}


def test_hitung_total_per_category_without_llm(px, closed):
    from app.chatbot.queries import run_query

    facts = run_query(
        closed, "total_per_kategori", {"kategori": "bahan baku"}, "2026-01"
    )
    assert facts["kategori"] == "Bahan Baku" and facts["total_keluar"] > 0
    assert "error" in run_query(
        closed, "total_per_kategori", {"kategori": "zzz"}, "2026-01"
    )
    assert "error" in run_query(closed, "laba_rugi", {}, "2031-01")


def test_cari_returns_cited_answer(px, closed, scripted_llm):
    out = ask(
        "biaya admin bank masuk kategori apa?",
        px=px,
        store=closed,
        llm=scripted_llm,
        embedder=HashingEmbedder(),
        today=TODAY,
    )
    assert out["intent"] == "cari"
    assert out["citations"] and "Sumber:" in out["answer"]


def test_cari_succeeds_via_wiki_without_embedder(px, closed, scripted_llm):
    out = ask(
        "biaya admin bank masuk kategori apa?",
        px=px,
        store=closed,
        llm=scripted_llm,
        embedder=None,
        today=TODAY,
    )
    assert out["intent"] == "cari"
    assert out["citations"] and "Sumber:" in out["answer"]
    assert out["retrieved_context"][0]["source_type"] == "wiki_page"


def test_cari_embedder_failure_returns_graceful_issue(px, closed, scripted_llm):
    # Test legacy vector search fallback when wiki is uncompiled
    with closed.lock, closed.connection:
        closed.connection.execute("DELETE FROM wiki_pages")

    class BrokenEmbedder:
        name = "broken"

        def embed(self, texts):
            raise RuntimeError("Embedder service unreachable")

    out = ask(
        "biaya admin bank masuk kategori apa?",
        px=px,
        store=closed,
        llm=scripted_llm,
        embedder=BrokenEmbedder(),
        today=TODAY,
    )
    assert out["intent"] == "cari"
    assert "gagal dijalankan" in out["answer"]
    assert any(i["code"] == "embedding_failed" for i in out.get("issues", []))


def test_cari_mismatched_model_returns_guidance(px, closed, scripted_llm):
    # Test legacy vector search fallback when wiki is uncompiled
    with closed.lock, closed.connection:
        closed.connection.execute("DELETE FROM wiki_pages")

    class OtherModelEmbedder:
        name = "api:different-model"

        def embed(self, texts):
            return [[0.1] * 128]

    out = ask(
        "biaya admin bank masuk kategori apa?",
        px=px,
        store=closed,
        llm=scripted_llm,
        embedder=OtherModelEmbedder(),
        today=TODAY,
    )
    assert out["intent"] == "cari"
    assert "diindeks menggunakan model" in out["answer"]
    assert any(i["code"] == "embed_model_mismatch" for i in out.get("issues", []))


def test_catat_stores_entry_and_flags_duplicate(px, closed, scripted_llm):
    first = ask(
        "beli kardus 85rb tanggal 15/01/2026",
        px=px,
        store=closed,
        llm=scripted_llm,
        today=TODAY,
    )
    assert first["intent"] == "catat"
    assert (
        first["entry"]["amount"],
        first["entry"]["date"],
        first["entry"]["category"],
    ) == (85_000, "2026-01-15", "Biaya-Operasional")
    assert first["entry"]["status"] == "pending"
    second = ask(
        "bayar kardus 85rb tanggal 16/01/2026",
        px=px,
        store=closed,
        llm=scripted_llm,
        today=TODAY,
    )
    assert (
        second["entry"]["status"] == "possible_duplicate"
        and "duplikat" in second["answer"]
    )
    assert len(rows(closed, "SELECT * FROM chat_entries")) == 2


def test_catat_entry_flows_into_next_closing(px, closed, scripted_llm, tmp_path):
    ask(
        "beli kardus 85rb tanggal 15/01/2026",
        px=px,
        store=closed,
        llm=scripted_llm,
        today=TODAY,
    )
    out = run_closing(
        "2026-01",
        px=px,
        store=closed,
        llm=scripted_llm,
        checkpointer=InMemorySaver(),
        run_id="close-2",
        packet_dir=str(tmp_path),
        auto_accept_review=True,
    )
    chat = [t for t in out["transactions"] if t["description"].startswith("[chat]")]
    assert (
        len(chat) == 1
        and chat[0]["account"] == "Kas Operasional"
        and chat[0]["amount"] == 85_000
    )


def test_catat_needs_exactly_one_amount(px, closed):
    out = ask("beli tepung", px=px, store=closed, llm=None, today=TODAY)
    assert out["intent"] in ("catat", "cari") and "entry" not in out


def test_cari_wiki_first_retrieval_with_clean_excerpt(px, closed):
    from app.wiki import WikiPage

    topic = WikiPage(
        slug="prosedur-otorisasi-kas",
        title="SOP Otorisasi Kas",
        kind="topic",
        body_markdown="Tata cara otorisasi kas operasional untuk kebutuhan harian pabrik lokality.\n\n---\n**Rujukan Sumber:** [doc_eval | SOP Kas]",
        outgoing_links=[],
        source_doc_ids=["doc_eval"],
    )
    idx = WikiPage(
        slug="index",
        title="Index",
        kind="index",
        body_markdown="[[prosedur-otorisasi-kas]]",
        outgoing_links=["prosedur-otorisasi-kas"],
    )
    closed.save_wiki_state([p.to_dict() for p in [idx, topic]], [])

    out = ask(
        "Bagaimana prosedur otorisasi kas operasional menurut SOP?",
        px=px,
        store=closed,
        llm=None,
        embedder=HashingEmbedder(),
        today=TODAY,
    )
    assert out["intent"] == "cari"
    answer = out["answer"]
    assert "Menurut SOP Otorisasi Kas" in answer
    assert "---\n**Rujukan Sumber:**" not in answer
    assert "[1]" in answer
    assert "Sumber:" in answer


def test_cari_fallback_to_vector_search_when_no_wiki(px, closed):
    closed.save_wiki_state([], [])
    out = ask(
        "bagaimana prosedur rekonsiliasi?",
        px=px,
        store=closed,
        llm=None,
        embedder=HashingEmbedder(),
        today=TODAY,
    )
    assert out["intent"] == "cari"
    assert "answer" in out
    assert len(out.get("retrieved_context", [])) > 0


def test_cari_rejects_out_of_range_citation_and_enforces_fallback_gates(px, closed):
    from app.wiki import WikiPage

    topic = WikiPage(
        slug="sop-admin",
        title="SOP Biaya Admin",
        kind="topic",
        body_markdown="Biaya admin bank dicatat ke Biaya Admin Bank.",
        outgoing_links=[],
        source_doc_ids=["doc_sop"],
    )
    idx = WikiPage(
        slug="index",
        title="Index",
        kind="index",
        body_markdown="[[sop-admin]]",
        outgoing_links=["sop-admin"],
    )
    closed.save_wiki_state([idx.to_dict(), topic.to_dict()], [])

    bad_cite_llm = FakeLlm(
        reply=lambda m: (
            '{"intent": "cari", "query_id": null, "params": {}}'
            if "Pilah niat" in str(m[0]["content"])
            else "Biaya admin bank dicatat sesuai SOP [1] dan [99]."
        )
    )
    out_wiki = ask(
        "biaya admin bank masuk kategori apa?",
        px=px,
        store=closed,
        llm=bad_cite_llm,
        today=TODAY,
    )
    assert "[99]" not in out_wiki["answer"]
    assert "grounding_gate_fallback" in {i["code"] for i in out_wiki["issues"]}

    # Legacy vector-search fallback must also enforce citation + number gates
    closed.save_wiki_state([], [])
    hallucinating_llm = FakeLlm(
        reply=lambda m: (
            '{"intent": "cari", "query_id": null, "params": {}}'
            if "Pilah niat" in str(m[0]["content"])
            else "Biaya admin bank Rp999.999.999 [1]."
        )
    )
    out_vec = ask(
        "biaya admin bank masuk kategori apa?",
        px=px,
        store=closed,
        llm=hallucinating_llm,
        embedder=HashingEmbedder(),
        today=TODAY,
    )
    assert "999.999.999" not in out_vec["answer"]
    assert "grounding_gate_fallback" in {i["code"] for i in out_vec["issues"]}


def test_catat_preserves_possible_duplicate_when_confirmation_required(
    px, closed, scripted_llm, tmp_path
):
    first = ask(
        "beli kardus 85rb tanggal 15/01/2026",
        px=px,
        store=closed,
        llm=scripted_llm,
        require_confirmation=True,
        today=TODAY,
    )
    assert first["entry"]["status"] == "draft"
    second = ask(
        "bayar kardus 85rb tanggal 16/01/2026",
        px=px,
        store=closed,
        llm=scripted_llm,
        require_confirmation=True,
        today=TODAY,
    )
    assert second["entry"]["status"] == "possible_duplicate"
    # Neither unconfirmed draft nor unconfirmed possible_duplicate enters closing automatically
    out = run_closing(
        "2026-01",
        px=px,
        store=closed,
        llm=scripted_llm,
        checkpointer=InMemorySaver(),
        run_id="close-dup-guard",
        packet_dir=str(tmp_path),
        auto_accept_review=True,
    )
    assert not [t for t in out["transactions"] if t["description"].startswith("[chat]")]


def test_classify_uses_fallback_period_and_category_keywords(px, closed):
    out = ask(
        "Kalau bahan bakunya berapa?",
        px=px,
        store=closed,
        llm=None,
        fallback_period="2026-01",
        history=[
            {"role": "user", "content": "Berapa laba bersih Januari 2026?"},
            {"role": "assistant", "content": "Laba bersih Januari 2026 ..."},
        ],
        today=TODAY,
    )
    assert out["intent"] == "hitung"
    assert out["query_id"] == "total_per_kategori"
    assert out["period"] == "2026-01"
    assert out["facts"]["kategori"] == "Bahan Baku"
