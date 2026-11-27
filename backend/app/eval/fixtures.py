"""Deterministic synthetic fixtures for evaluation suite."""

from __future__ import annotations

import json
from pathlib import Path

from app.ledger.pnl import build_ledger, check_invariants, compute_pnl
from app.closing.state import Transaction
from app.ingestion.store import IngestStore, now
from app.ledger.repository import ensure_schema, save_closing
from app.rag.embedder import Embedder, embed_texts, to_blob
from app.wiki import (
    WikiPage,
    append_log_markdown,
    extract_wiki_links,
    render_index_markdown,
)

RUN_ID = "eval_close_2026_01"
PERIOD = "2026-01"


def build_eval_store(
    embedder: Embedder | None = None,
    db_path: str | Path = ":memory:",
    seed_wiki: bool = True,
) -> IngestStore:
    """Build a reproducible, anonymized IngestStore seeded for evaluation.

    Contains:
    - 2026-01 closed ledger with verified PnL, capex exclusion, internal transfers.
    - An existing 120.000 entry near 2026-01-10 to test duplicate-detection.
    - SOP policy chunks covering categories, reconciliation, and DEBET/KREDIT rules.

    Args:
        embedder: Optional policy embedder (e.g. HashingEmbedder or OllamaEmbedder).
        db_path: Database path or ":memory:".

    Returns:
        Seeded IngestStore.
    """
    store = IngestStore(db_path)
    ensure_schema(store)

    transactions: list[Transaction] = [
        Transaction(
            id="tx_rev_1",
            account="Bank Nusantara",
            date="2026-01-03",
            direction="in",
            amount=25_000_000,
            description="Transfer penjualan reseller Surabaya",
            notes=["penjualan", "reseller"],
            bank_line_id="bl_1",
            book_entry_ids=["be_1"],
            evidence_ids=[],
            kind="bank_line",
            category="Pendapatan Usaha (Penjualan Produk)",
            confidence=0.95,
            category_source="rule",
            reason="penjualan",
        ),
        Transaction(
            id="tx_rev_2",
            account="Bank Swadaya",
            date="2026-01-12",
            direction="in",
            amount=18_000_000,
            description="Penerimaan marketplace Tokopedia",
            notes=["marketplace"],
            bank_line_id="bl_2",
            book_entry_ids=["be_2"],
            evidence_ids=[],
            kind="bank_line",
            category="Pendapatan Usaha (Penjualan Produk)",
            confidence=0.92,
            category_source="rule",
            reason="marketplace",
        ),
        Transaction(
            id="tx_cogs_1",
            account="Bank Nusantara",
            date="2026-01-05",
            direction="out",
            amount=12_500_000,
            description="Beli tepung mocaf 1 ton vendor Magelang",
            notes=["tepung", "mocaf"],
            bank_line_id="bl_3",
            book_entry_ids=["be_3"],
            evidence_ids=["ev_1"],
            kind="bank_line",
            category="Bahan Baku",
            confidence=0.98,
            category_source="rule",
            reason="tepung mocaf",
        ),
        Transaction(
            id="tx_cogs_2",
            account="Bank Swadaya",
            date="2026-01-15",
            direction="out",
            amount=4_200_000,
            description="Beli tepung beras dan jagung",
            notes=["tepung", "beras", "jagung"],
            bank_line_id="bl_4",
            book_entry_ids=["be_4"],
            evidence_ids=[],
            kind="bank_line",
            category="Bahan Baku",
            confidence=0.95,
            category_source="rule",
            reason="tepung",
        ),
        Transaction(
            id="tx_opex_1",
            account="Bank Nusantara",
            date="2026-01-08",
            direction="out",
            amount=6_500_000,
            description="Gaji tim produksi 5 orang",
            notes=["gaji", "upah"],
            bank_line_id="bl_5",
            book_entry_ids=["be_5"],
            evidence_ids=[],
            kind="bank_line",
            category="Biaya-Gaji Karyawan",
            confidence=0.95,
            category_source="rule",
            reason="gaji",
        ),
        Transaction(
            id="tx_opex_2",
            account="Kas Operasional",
            date="2026-01-10",
            direction="out",
            amount=120_000,
            description="Bayar ongkir ekspedisi kardus",
            notes=["ongkir"],
            bank_line_id=None,
            book_entry_ids=["be_6"],
            evidence_ids=[],
            kind="cash_report",
            category="Biaya-Ongkir",
            confidence=0.90,
            category_source="rule",
            reason="ongkir",
        ),
        Transaction(
            id="tx_opex_3",
            account="Kas Operasional",
            date="2026-01-18",
            direction="out",
            amount=1_800_000,
            description="Tagihan listrik pabrik dan internet",
            notes=["listrik", "internet"],
            bank_line_id=None,
            book_entry_ids=["be_7"],
            evidence_ids=[],
            kind="cash_report",
            category="Biaya-Operasional",
            confidence=0.90,
            category_source="rule",
            reason="listrik",
        ),
        Transaction(
            id="tx_opex_4",
            account="Kas Operasional",
            date="2026-01-22",
            direction="out",
            amount=450_000,
            description="Beli ATK dan nota kontan",
            notes=["atk"],
            bank_line_id=None,
            book_entry_ids=["be_8"],
            evidence_ids=[],
            kind="cash_report",
            category="Biaya-Perlengkapan Kantor dan Administrasi",
            confidence=0.88,
            category_source="rule",
            reason="atk",
        ),
        Transaction(
            id="tx_oth_inc",
            account="Bank Nusantara",
            date="2026-01-31",
            direction="in",
            amount=35_000,
            description="Bunga jasa giro Bank Nusantara",
            notes=["bunga"],
            bank_line_id="bl_6",
            book_entry_ids=["be_9"],
            evidence_ids=[],
            kind="bank_line",
            category="Pendapatan Bunga",
            confidence=0.99,
            category_source="rule",
            reason="bunga",
        ),
        Transaction(
            id="tx_oth_exp",
            account="Bank Nusantara",
            date="2026-01-31",
            direction="out",
            amount=25_000,
            description="Biaya administrasi bulanan Bank Nusantara",
            notes=["admin bank"],
            bank_line_id="bl_7",
            book_entry_ids=["be_10"],
            evidence_ids=[],
            kind="bank_line",
            category="Biaya Admin Bank",
            confidence=0.99,
            category_source="rule",
            reason="admin bank",
        ),
        Transaction(
            id="tx_tax",
            account="Bank Nusantara",
            date="2026-01-20",
            direction="out",
            amount=500_000,
            description="Setoran PPh final MPN",
            notes=["pajak", "mpn"],
            bank_line_id="bl_8",
            book_entry_ids=["be_11"],
            evidence_ids=[],
            kind="bank_line",
            category="Pajak",
            confidence=0.95,
            category_source="rule",
            reason="pajak",
        ),
        # Non-PnL capex
        Transaction(
            id="tx_capex_1",
            account="Bank Nusantara",
            date="2026-01-14",
            direction="out",
            amount=7_500_000,
            description="Beli mesin continuous sealer",
            notes=["mesin", "aset"],
            bank_line_id="bl_9",
            book_entry_ids=["be_12"],
            evidence_ids=[],
            kind="bank_line",
            category="Pembelian Aset",
            confidence=0.92,
            category_source="rule",
            reason="aset",
        ),
        # Internal transfers (Bank Swadaya -> Bank Nusantara)
        Transaction(
            id="tx_trf_out",
            account="Bank Swadaya",
            date="2026-01-16",
            direction="out",
            amount=5_000_000,
            description="Transfer dana internal Bank Swadaya ke Bank Nusantara",
            notes=["transfer antar rekening"],
            bank_line_id="bl_10",
            book_entry_ids=["be_13"],
            evidence_ids=[],
            kind="internal_transfer",
            category="Transfer Antar Rekening",
            confidence=0.99,
            category_source="rule",
            reason="transfer internal",
        ),
        Transaction(
            id="tx_trf_in",
            account="Bank Nusantara",
            date="2026-01-16",
            direction="in",
            amount=5_000_000,
            description="Terima transfer dana internal dari Bank Swadaya",
            notes=["transfer antar rekening"],
            bank_line_id="bl_11",
            book_entry_ids=["be_14"],
            evidence_ids=[],
            kind="internal_transfer",
            category="Transfer Antar Rekening",
            confidence=0.99,
            category_source="rule",
            reason="transfer internal",
        ),
    ]

    ledger = build_ledger(transactions)
    pnl = compute_pnl(ledger)
    invariants = check_invariants(ledger, pnl, [])

    closing_state = {
        "run_id": RUN_ID,
        "period": PERIOD,
        "ledger": ledger,
        "pnl": pnl,
        "invariants": invariants,
        "verdict": {
            "passed": True,
            "unsupported_numbers": [],
            "attempts": 1,
            "used_template": False,
        },
        "report": (
            "Laba rugi Januari 2026: pendapatan Rp43.000.000, HPP bahan baku Rp16.700.000, "
            "laba kotor Rp26.300.000, beban operasional Rp8.870.000, laba bersih Rp16.940.000."
        ),
        "packet_path": None,
    }
    save_closing(store, closing_state)

    # Insert seeded documents and chunks
    policy_chunks_data = [
        (
            "eval_chunk_1",
            "doc_eval_sop",
            "SOP Pencatatan Uang Keluar",
            "B. Kategori",
            1,
            (
                "Biaya administrasi bank dan biaya transfer masuk kategori Biaya Admin Bank, bukan operasional. "
                "Pembelian bahan produksi seperti tepung mocaf, beras, jagung, dan bumbu masuk kategori Bahan Baku. "
                "Pengeluaran jasa kirim dan kurir dicatat sebagai Biaya-Ongkir. "
                "Pembelian mesin produksi dan peralatan jangka panjang masuk kategori Pembelian Aset (capex) "
                "dan tidak mengurangi laba operasional."
            ),
        ),
        (
            "eval_chunk_2",
            "doc_eval_sop",
            "SOP Rekonsiliasi Bank",
            "C. Selisih Rekonsiliasi",
            2,
            (
                "Rekonsiliasi bank membandingkan mutasi bank dengan rekap internal secara periodik. "
                "Terdapat enam jenis selisih yang sah: (1) belum tercatat, (2) nominal salah, (3) tanggal salah, "
                "(4) transfer antar rekening, (5) biaya administrasi bank, dan (6) transaksi lain. "
                "Setiap selisih wajib memiliki keterangan tertulis."
            ),
        ),
        (
            "eval_chunk_3",
            "doc_eval_sop",
            "SOP Format Cash Report",
            "A. Konvensi Debet Kredit",
            3,
            (
                "Dalam laporan Cash Report internal PT Lokal Komoditi Indonesia, kolom DEBET adalah uang masuk "
                "(penerimaan/cash in) dan kolom KREDIT adalah uang keluar (pengeluaran/cash out). "
                "Konvensi ini terbalik dari rekening koran bank."
            ),
        ),
        (
            "eval_chunk_4",
            "doc_eval_sop",
            "SOP Akuntansi",
            "D. Transfer Antar Rekening",
            4,
            (
                "Perpindahan dana antar rekening milik perusahaan (Bank Swadaya, Bank Nusantara, Kas Operasional) dikategorikan sebagai "
                "Transfer Antar Rekening. Transaksi ini dikecualikan dari perhitungan pendapatan dan biaya, "
                "sehingga tidak mempengaruhi laba bersih (net profit)."
            ),
        ),
    ]

    texts = [c[5] for c in policy_chunks_data]
    vectors, embed_model = (
        embed_texts(embedder, texts)
        if embedder is not None
        else ([None] * len(texts), None)
    )

    with store.lock, store.connection:
        c = store.connection
        c.execute(
            """INSERT INTO documents (id, hash, mime, doc_type, account, source, path,
                                      first_seen_at, last_seen_at, last_run_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(id) DO NOTHING""",
            (
                "doc_eval_sop",
                "hash_eval_sop",
                "application/pdf",
                "policy",
                None,
                "upload",
                "data/uploads/SOP_Lokality.pdf",
                now(),
                now(),
                RUN_ID,
            ),
        )
        c.execute(
            """INSERT INTO policy_documents (doc_id, title, markdown, images_found, images_described, updated_at)
               VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT(doc_id) DO NOTHING""",
            (
                "doc_eval_sop",
                "SOP Keuangan PT Lokal Komoditi Indonesia",
                "# SOP Keuangan",
                0,
                0,
                now(),
            ),
        )
        c.execute("DELETE FROM policy_chunks WHERE doc_id = ?", ("doc_eval_sop",))
        c.executemany(
            """INSERT INTO policy_chunks (id, doc_id, title, section, ord, text, embedding, embed_model)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            [
                (
                    chunk_id,
                    doc_id,
                    title,
                    section,
                    ord_num,
                    text,
                    to_blob(vectors[idx]) if vectors[idx] else None,
                    embed_model,
                )
                for idx, (chunk_id, doc_id, title, section, ord_num, text) in enumerate(
                    policy_chunks_data
                )
            ],
        )

    if seed_wiki:
        topic_1_body = (
            f"## Kategori Pengeluaran\n\n{policy_chunks_data[0][5]}\n\n"
            f"Lihat juga alur [[rekonsiliasi-bank|Rekonsiliasi Bank]].\n\n"
            f"---\n**Rujukan Sumber:** [doc_eval_sop | SOP Pencatatan Uang Keluar § Kategori]\n"
        )
        topic_2_body = (
            f"## Selisih Rekonsiliasi Bank\n\n{policy_chunks_data[1][5]}\n\n"
            f"Terkait dengan [[kategori-pengeluaran-kas|Kategori Pengeluaran]] dan "
            f"[[transfer-antar-rekening|Transfer Antar Rekening]].\n\n"
            f"---\n**Rujukan Sumber:** [doc_eval_sop | SOP Rekonsiliasi Bank § Selisih]\n"
        )
        topic_3_body = (
            f"## Konvensi Debet Kredit\n\n{policy_chunks_data[2][5]}\n\n"
            f"Berlaku untuk seluruh pencatatan [[kategori-pengeluaran-kas|Kategori Pengeluaran]].\n\n"
            f"---\n**Rujukan Sumber:** [doc_eval_sop | SOP Format Cash Report § Konvensi]\n"
        )
        topic_4_body = (
            f"## Transfer Antar Rekening\n\n{policy_chunks_data[3][5]}\n\n"
            f"Wajib dicatat pada [[rekonsiliasi-bank|Rekonsiliasi Bank]].\n\n"
            f"---\n**Rujukan Sumber:** [doc_eval_sop | SOP Akuntansi § Transfer]\n"
        )

        wiki_topics = [
            WikiPage(
                slug="kategori-pengeluaran-kas",
                title="SOP Pencatatan Uang Keluar: Kategori",
                kind="topic",
                body_markdown=topic_1_body,
                outgoing_links=["rekonsiliasi-bank"],
                source_doc_ids=["doc_eval_sop"],
                version=1,
                created_at=now(),
                updated_at=now(),
            ),
            WikiPage(
                slug="rekonsiliasi-bank",
                title="SOP Rekonsiliasi Bank: Selisih Rekonsiliasi",
                kind="topic",
                body_markdown=topic_2_body,
                outgoing_links=["kategori-pengeluaran-kas", "transfer-antar-rekening"],
                source_doc_ids=["doc_eval_sop"],
                version=1,
                created_at=now(),
                updated_at=now(),
            ),
            WikiPage(
                slug="konvensi-debet-kredit",
                title="SOP Format Cash Report: Konvensi Debet Kredit",
                kind="topic",
                body_markdown=topic_3_body,
                outgoing_links=["kategori-pengeluaran-kas"],
                source_doc_ids=["doc_eval_sop"],
                version=1,
                created_at=now(),
                updated_at=now(),
            ),
            WikiPage(
                slug="transfer-antar-rekening",
                title="SOP Akuntansi: Transfer Antar Rekening",
                kind="topic",
                body_markdown=topic_4_body,
                outgoing_links=["rekonsiliasi-bank"],
                source_doc_ids=["doc_eval_sop"],
                version=1,
                created_at=now(),
                updated_at=now(),
            ),
        ]
        index_md = render_index_markdown(wiki_topics)
        index_page = WikiPage(
            slug="index",
            title="Indeks SOP dan Kebijakan Akuntansi Lokality",
            kind="index",
            body_markdown=index_md,
            outgoing_links=extract_wiki_links(index_md),
            source_doc_ids=[],
            version=1,
            created_at=now(),
            updated_at=now(),
        )
        log_md = append_log_markdown("", now(), ["Inisialisasi wiki evaluasi."])
        log_page = WikiPage(
            slug="log",
            title="Catatan Pembaruan Wiki",
            kind="log",
            body_markdown=log_md,
            outgoing_links=extract_wiki_links(log_md),
            source_doc_ids=[],
            version=1,
            created_at=now(),
            updated_at=now(),
        )
        wiki_pages = [p.to_dict() for p in [index_page, log_page, *wiki_topics]]
        wiki_sources = [
            {
                "doc_id": "doc_eval_sop",
                "file_hash": "hash_eval_sop",
                "markdown_hash": "hash_eval_sop_md",
                "page_count": 1,
                "synced_at": now(),
            }
        ]
        store.save_wiki_state(wiki_pages, wiki_sources)

    return store
