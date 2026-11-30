from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api.v1.ctb.app import create_app
from app.engine_settings import Settings
from app.ingestion.store import IngestStore
from app.ledger.repository import ensure_schema
from app.wiki import (
    WikiPage,
    WikiSourceRecord,
    append_log_markdown,
    compile_wiki_incremental,
    extract_source_citations,
    extract_wiki_links,
    lint_wiki,
    render_index_markdown,
    search_wiki,
    slugify,
    sync_wiki_to_dir,
)


def test_slugify():
    assert slugify("SOP Rekonsiliasi Bank") == "sop-rekonsiliasi-bank"
    assert slugify("Pengeluaran Kas & Biaya-Biaya!") == "pengeluaran-kas-biaya-biaya"
    assert slugify("   ---   ") == "halaman"
    assert slugify("Kategori: Bahan Baku (Mocaf)") == "kategori-bahan-baku-mocaf"


def test_extract_links_and_citations():
    text = (
        "Lihat juga alur [[rekonsiliasi-bank|Rekonsiliasi Bank]] dan [[pengeluaran-kas]].\n"
        "Rujukan: [doc-123 | SOP Pengeluaran Kas § 2] dan [doc-456]."
    )
    links = extract_wiki_links(text)
    assert links == ["rekonsiliasi-bank", "pengeluaran-kas"]

    citations = extract_source_citations(text)
    assert citations == ["doc-123", "doc-456"]


def test_render_index_and_log():
    topic1 = WikiPage(
        slug="rekonsiliasi-bank",
        title="Rekonsiliasi Bank",
        kind="topic",
        body_markdown="Alur rekonsiliasi bulanan rekening bank.",
    )
    topic2 = WikiPage(
        slug="kas-kecil",
        title="Kas Kecil",
        kind="topic",
        body_markdown="Pengelolaan kas operasional harian.",
    )

    index_md = render_index_markdown([topic1, topic2])
    assert "[[kas-kecil|Kas Kecil]]" in index_md
    assert "[[rekonsiliasi-bank|Rekonsiliasi Bank]]" in index_md

    log_md = append_log_markdown(
        "", "2026-01-20T10:00:00", ["Kompilasi awal dokumen SOP."]
    )
    assert "## [2026-01-20T10:00:00]" in log_md
    assert "- Kompilasi awal dokumen SOP." in log_md


def test_sync_wiki_to_dir(tmp_path: Path):
    pages = [
        WikiPage(
            slug="index",
            title="Indeks",
            kind="index",
            body_markdown="# Indeks\n\n- [[topik-1|Topik 1]]",
            outgoing_links=["topik-1"],
        ),
        WikiPage(
            slug="log",
            title="Log",
            kind="log",
            body_markdown="# Log\n\n## [2026-01-01]\n- Inisialisasi",
        ),
        WikiPage(
            slug="topik-1",
            title="Topik 1",
            kind="topic",
            body_markdown="## Isi Topik 1\n\nPenjelasan detail.",
        ),
    ]

    target = tmp_path / "wiki_export"
    sync_wiki_to_dir(pages, target)

    assert (target / "index.md").exists()
    assert (target / "log.md").exists()
    assert (target / "topics" / "topik-1.md").exists()
    assert "# Indeks" in (target / "index.md").read_text(encoding="utf-8")
    assert "## Isi Topik 1" in (target / "topics" / "topik-1.md").read_text(
        encoding="utf-8"
    )


def test_lint_wiki_clean_and_findings():
    topic = WikiPage(
        slug="alur-kas",
        title="Alur Kas",
        kind="topic",
        body_markdown="Pencatatan kas operasional. [doc-1 | SOP Kas]",
        outgoing_links=[],
        source_doc_ids=["doc-1"],
    )
    index_page = WikiPage(
        slug="index",
        title="Indeks",
        kind="index",
        body_markdown="Daftar topik: [[alur-kas|Alur Kas]]",
        outgoing_links=["alur-kas"],
    )

    clean_report = lint_wiki([index_page, topic])
    assert clean_report.ok is True
    assert len(clean_report.findings) == 0

    # Broken link
    broken_topic = WikiPage(
        slug="alur-kas",
        title="Alur Kas",
        kind="topic",
        body_markdown="Pencatatan kas. Lihat [[halaman-hilang]].",
        outgoing_links=["halaman-hilang"],
        source_doc_ids=["doc-1"],
    )
    report_broken = lint_wiki([index_page, broken_topic])
    assert report_broken.ok is False
    assert any(f.code == "broken_link" for f in report_broken.findings)

    # Empty page
    empty_topic = WikiPage(
        slug="kosong",
        title="Kosong",
        kind="topic",
        body_markdown="   ",
        outgoing_links=[],
        source_doc_ids=["doc-1"],
    )
    report_empty = lint_wiki([index_page, empty_topic])
    assert any(f.code == "empty_page" for f in report_empty.findings)

    # Unindexed topic
    unindexed = WikiPage(
        slug="tidak-terdaftar",
        title="Tidak Terdaftar",
        kind="topic",
        body_markdown="Topik tanpa pranala dari index. [doc-1 | SOP]",
        outgoing_links=[],
        source_doc_ids=["doc-1"],
    )
    report_unindexed = lint_wiki([index_page, unindexed])
    assert any(f.code == "unindexed_topic" for f in report_unindexed.findings)


def test_compiler_incremental():
    docs = [
        {
            "doc_id": "doc_sop_1",
            "title": "SOP Pengeluaran Kas",
            "markdown": "# SOP Pengeluaran Kas\n\n## Persetujuan\n\nTransaksi di atas 500rb butuh approval PIC.\n\n## Bukti Nota\n\nSetiap belanja wajib nota.",
            "file_hash": "hash_sop_1",
            "page_count": 2,
        }
    ]

    # Run 1: initial compile
    result1 = compile_wiki_incremental(
        documents=docs,
        existing_pages=[],
        existing_sources=[],
        force=False,
    )
    assert result1.pages_created > 0
    assert len(result1.pages) >= 3  # index, log, plus topics
    assert len(result1.sources) == 1

    # Run 2: incremental with same documents (no changes)
    result2 = compile_wiki_incremental(
        documents=docs,
        existing_pages=result1.pages,
        existing_sources=result1.sources,
        force=False,
    )
    assert result2.pages_created == 0
    assert result2.pages_updated == 0
    assert result2.pages_unchanged == len(result1.pages)

    # Run 3: force compile
    result3 = compile_wiki_incremental(
        documents=docs,
        existing_pages=result1.pages,
        existing_sources=result1.sources,
        force=True,
    )
    assert result3.pages_updated > 0


def test_retriever_search_wiki(tmp_path: Path):
    db_path = tmp_path / "test_wiki.db"
    store = IngestStore(db_path)
    ensure_schema(store)

    with store.lock, store.connection:
        store.connection.execute(
            "INSERT INTO documents (id, hash, mime, doc_type, account, source, path, first_seen_at, last_seen_at, last_run_id) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "doc-sop",
                "h1",
                "application/pdf",
                "policy",
                None,
                "upload",
                "sop.pdf",
                "2026-01-01",
                "2026-01-01",
                "r1",
            ),
        )

    topic_kas = WikiPage(
        slug="pengeluaran-kas",
        title="SOP Pengeluaran Kas",
        kind="topic",
        body_markdown="Tata cara pengeluaran kas operasional dan pencatatan kasbon. Lihat [[persetujuan-biaya]].",
        outgoing_links=["persetujuan-biaya"],
        source_doc_ids=["doc-sop"],
    )
    topic_approval = WikiPage(
        slug="persetujuan-biaya",
        title="Persetujuan Biaya dan Limit Approval",
        kind="topic",
        body_markdown="Limit approval belanja di atas Rp500.000 wajib persetujuan direktur.",
        outgoing_links=[],
        source_doc_ids=["doc-sop"],
    )
    index_page = WikiPage(
        slug="index",
        title="Indeks",
        kind="index",
        body_markdown="[[pengeluaran-kas]] [[persetujuan-biaya]]",
        outgoing_links=["pengeluaran-kas", "persetujuan-biaya"],
    )

    store.save_wiki_state(
        [p.to_dict() for p in [index_page, topic_kas, topic_approval]],
        [
            {
                "doc_id": "doc-sop",
                "file_hash": "h1",
                "markdown_hash": "m1",
                "page_count": 1,
            }
        ],
    )

    # Search for kas -> should retrieve pengeluaran-kas and 1-hop expand persetujuan-biaya
    hits = search_wiki(store, "bagaimana prosedur pengeluaran kas?")
    slugs = [h.slug for h in hits]
    assert "pengeluaran-kas" in slugs
    assert "persetujuan-biaya" in slugs

    # Search unrelated -> should return empty list
    unrelated = search_wiki(store, "apakah ada resep kue brownies?")
    assert unrelated == []
    store.close()


def test_wiki_api_routes(tmp_path: Path):
    db_path = tmp_path / "api_wiki.db"
    store = IngestStore(db_path)
    ensure_schema(store)

    with store.lock, store.connection:
        store.connection.execute(
            "INSERT INTO documents (id, hash, mime, doc_type, account, source, path, first_seen_at, last_seen_at, last_run_id) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "doc-pembelian",
                "h1",
                "application/pdf",
                "policy",
                None,
                "upload",
                "pembelian.pdf",
                "2026-01-01",
                "2026-01-01",
                "r1",
            ),
        )

    topic = WikiPage(
        slug="kebijakan-pembelian",
        title="Kebijakan Pembelian",
        kind="topic",
        body_markdown="Aturan pembelian bahan baku. [doc-pembelian]",
        outgoing_links=[],
        source_doc_ids=["doc-pembelian"],
    )
    index_page = WikiPage(
        slug="index",
        title="Indeks",
        kind="index",
        body_markdown="[[kebijakan-pembelian]]",
        outgoing_links=["kebijakan-pembelian"],
    )
    store.save_wiki_state(
        [index_page.to_dict(), topic.to_dict()],
        [
            {
                "doc_id": "doc-pembelian",
                "file_hash": "h1",
                "markdown_hash": "m1",
                "page_count": 1,
            }
        ],
    )
    store.close()

    settings = Settings(
        db_path=str(db_path),
        spans_path=str(tmp_path / "spans.db"),
        packets_dir=str(tmp_path / "packets"),
        uploads_dir=str(tmp_path / "uploads"),
        checkpoints_path=str(tmp_path / "checkpoints.db"),
        auth_disabled=True,
        secret="test",
    )
    app = create_app(settings)
    with TestClient(app) as client:
        # GET /api/wiki
        res = client.get("/api/wiki")
        assert res.status_code == 200
        data = res.json()
        assert data["count"] == 2

        # GET /api/wiki/{slug}
        res_topic = client.get("/api/wiki/kebijakan-pembelian")
        assert res_topic.status_code == 200
        assert res_topic.json()["page"]["title"] == "Kebijakan Pembelian"

        # GET /api/wiki/not-found -> 404
        res_404 = client.get("/api/wiki/tidak-ada")
        assert res_404.status_code == 404

        # POST /api/wiki/lint
        res_lint = client.get if False else client.post("/api/wiki/lint")
        assert res_lint.status_code == 200
        assert res_lint.json()["ok"] is True


def test_split_markdown_into_topics_disambiguates_shared_headings():
    docs = [
        {
            "doc_id": "doc_sop_rekonsiliasi",
            "title": "SOP Rekonsiliasi Bank",
            "markdown": "# SOP Rekonsiliasi Bank\n\n## A. Tujuan\nTujuan rekonsiliasi bank.\n\n## D. Prosedur\nProsedur rekonsiliasi.",
            "file_hash": "hash_1",
            "page_count": 1,
        },
        {
            "doc_id": "doc_sop_pengeluaran",
            "title": "SOP Pengeluaran Kas",
            "markdown": "# SOP Pengeluaran Kas\n\n## A. Tujuan\nTujuan pengeluaran kas.\n\n## D. Prosedur\nProsedur pengeluaran kas.",
            "file_hash": "hash_2",
            "page_count": 1,
        },
    ]

    result = compile_wiki_incremental(
        documents=docs,
        existing_pages=[],
        existing_sources=[],
        force=True,
    )

    slugs = {p.slug for p in result.pages if p.kind == "topic"}
    # Both "A. Tujuan" sections should have unique doc-prefixed slugs
    assert "sop-rekonsiliasi-bank-a-tujuan" in slugs
    assert "sop-pengeluaran-kas-a-tujuan" in slugs
    assert "sop-rekonsiliasi-bank-d-prosedur" in slugs
    assert "sop-pengeluaran-kas-d-prosedur" in slugs
    # None should collide or overwrite
    assert len([p for p in result.pages if p.kind == "topic"]) == 6


def test_auto_cross_linking_concepts():
    docs = [
        {
            "doc_id": "doc_rekonsiliasi",
            "title": "SOP Rekonsiliasi Bank",
            "markdown": "# Rekonsiliasi Bank\n\nProsedur rekonsiliasi rekening koran bulanan.",
            "file_hash": "h_rek",
            "page_count": 1,
        },
        {
            "doc_id": "doc_pengeluaran",
            "title": "SOP Pengeluaran Kas",
            "markdown": "# Pengeluaran Kas\n\nSebelum transfer pastikan Rekonsiliasi Bank telah selesai.",
            "file_hash": "h_peng",
            "page_count": 1,
        },
    ]

    result = compile_wiki_incremental(
        documents=docs,
        existing_pages=[],
        existing_sources=[],
        force=True,
    )

    pengeluaran_page = next(p for p in result.pages if p.slug == "sop-pengeluaran-kas")
    assert (
        "[[sop-rekonsiliasi-bank|Rekonsiliasi Bank]]" in pengeluaran_page.body_markdown
    )
    assert "sop-rekonsiliasi-bank" in pengeluaran_page.outgoing_links


def test_lint_wiki_with_llm_contradiction():
    from app.llm.client import LlmResult

    class FakeLlmContradiction:
        model = "fake-deepseek"

        def __init__(self, response_text: str):
            self.response_text = response_text

        def complete(self, messages: list[dict], **kwargs) -> LlmResult:
            return LlmResult(text=self.response_text, model=self.model)

    topic1 = WikiPage(
        slug="topik-a",
        title="Topik A",
        kind="topic",
        body_markdown="Batas kas Rp500.000. [doc-1]",
        source_doc_ids=["doc-1"],
    )
    topic2 = WikiPage(
        slug="topik-b",
        title="Topik B",
        kind="topic",
        body_markdown="Batas kas Rp1.000.000. [doc-2]",
        source_doc_ids=["doc-2"],
    )
    index_page = WikiPage(
        slug="index",
        title="Indeks",
        kind="index",
        body_markdown="[[topik-a]] [[topik-b]]",
        outgoing_links=["topik-a", "topik-b"],
    )

    # 1. Clean report when LLM says no contradiction
    llm_clean = FakeLlmContradiction("TIDAK ADA KONTRADIKSI")
    report_clean = lint_wiki([index_page, topic1, topic2], llm=llm_clean)
    assert report_clean.ok is True
    assert not any(f.code == "contradiction" for f in report_clean.findings)

    # 2. Warning when LLM flags a contradiction
    llm_conflict = FakeLlmContradiction(
        "Kontradiksi antara Topik A dan Topik B mengenai limit kasbon."
    )
    report_conflict = lint_wiki([index_page, topic1, topic2], llm=llm_conflict)
    assert any(f.code == "contradiction" for f in report_conflict.findings)


def test_search_wiki_with_llm_navigation(tmp_path: Path):
    from app.llm.client import LlmResult

    class FakeLlmNavigation:
        model = "fake-deepseek"

        def complete(self, messages: list[dict], **kwargs) -> LlmResult:
            return LlmResult(text="sop-b, sop-a", model=self.model)

    store = IngestStore(tmp_path / "nav_wiki.db")
    ensure_schema(store)

    p_a = WikiPage(
        slug="sop-a", title="SOP A", kind="topic", body_markdown="Detail SOP A"
    )
    p_b = WikiPage(
        slug="sop-b", title="SOP B", kind="topic", body_markdown="Detail SOP B"
    )
    idx = WikiPage(
        slug="index",
        title="Index",
        kind="index",
        body_markdown="[[sop-a]] [[sop-b]]",
        outgoing_links=["sop-a", "sop-b"],
    )
    store.save_wiki_state([p.to_dict() for p in [idx, p_a, p_b]], [])

    hits = search_wiki(store, "pertanyaan umum", llm=FakeLlmNavigation())
    slugs = [h.slug for h in hits]
    assert slugs[0] == "sop-b"
    assert slugs[1] == "sop-a"
    store.close()


def test_extract_wiki_links_ignores_code_spans():
    text = (
        "Gunakan format `[[slug|Judul]]` atau:\n"
        "```md\n[[contoh-kode|Contoh]]\n```\n"
        "Lihat [[topik-nyata|Topik Nyata]]."
    )
    assert extract_wiki_links(text) == ["topik-nyata"]


def test_compile_wiki_incremental_passes_lint_without_broken_index_link():
    docs = [
        {
            "doc_id": "doc_sop_1",
            "title": "SOP Kas Operasional",
            "markdown": "# SOP Kas Operasional\n\n## Tujuan\nMengatur pengeluaran kas harian.\n\n## Prosedur\nWajib lampirkan nota asli.",
            "file_hash": "h1",
            "page_count": 1,
        }
    ]
    res = compile_wiki_incremental(
        documents=docs,
        existing_pages=[],
        existing_sources=[],
        force=False,
    )
    assert len(res.pages) >= 4
    report = lint_wiki(res.pages)
    assert report.ok is True
    assert not any(f.code == "broken_link" for f in report.findings)


def test_wiki_llm_calls_emit_spans_when_px_provided(tmp_path: Path):
    from app.llm.client import LlmResult
    from app.observability.tracing import Phoenix

    class FakeLlm:
        model = "fake-deepseek"

        def complete(self, messages: list[dict], **kwargs) -> LlmResult:
            prompt = str(messages[0]["content"])
            text = (
                "TIDAK ADA KONTRADIKSI" if "kontradiksi" in prompt.lower() else "sop-a"
            )
            return LlmResult(text=text, model=self.model, tokens_in=12, tokens_out=4)

    spans_db = tmp_path / "spans.db"
    px = Phoenix(endpoint="", spans_path=str(spans_db))
    store = IngestStore(tmp_path / "traced_wiki.db")
    ensure_schema(store)

    p_a = WikiPage(
        slug="sop-a",
        title="SOP A",
        kind="topic",
        body_markdown="Detail SOP A [doc-1]",
        source_doc_ids=["doc-1"],
    )
    p_b = WikiPage(
        slug="sop-b",
        title="SOP B",
        kind="topic",
        body_markdown="Detail SOP B [doc-2]",
        source_doc_ids=["doc-2"],
    )
    idx = WikiPage(
        slug="index",
        title="Index",
        kind="index",
        body_markdown="[[sop-a]] [[sop-b]]",
        outgoing_links=["sop-a", "sop-b"],
    )
    store.save_wiki_state([p.to_dict() for p in [idx, p_a, p_b]], [])

    with px.run("chat_wiki_trace", name="chat", flow="chat"):
        search_wiki(store, "pertanyaan", llm=FakeLlm(), px=px)
        lint_wiki([idx, p_a, p_b], llm=FakeLlm(), px=px)
    px.shutdown()

    with sqlite3.connect(spans_db) as con:
        names = {r[0] for r in con.execute("SELECT name FROM spans").fetchall()}
    assert {"wiki_navigate", "wiki_contradiction"} <= names
    store.close()
