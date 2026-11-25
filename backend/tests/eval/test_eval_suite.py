from __future__ import annotations

import json

from app.eval.fixtures import build_eval_store
from app.eval.runner import (
    compute_means,
    evaluate_suite,
    load_dataset,
    render_markdown_report,
    write_reports,
)
from app.ledger.repository import latest_closing
from app.rag.embedder import HashingEmbedder


def test_golden_dataset_structure():
    dataset = load_dataset()
    assert len(dataset) >= 12
    categories = {s.category for s in dataset}
    assert categories == {"hitung", "cari", "catat", "honest_refusal"}


def test_fixture_invariants():
    store = build_eval_store(embedder=HashingEmbedder())
    try:
        closing = latest_closing(store, "2026-01")
        assert closing is not None
        assert closing["net_profit"] == 16_940_000
        pnl = json.loads(closing["pnl"])
        assert pnl["revenue"] == 43_000_000
        assert pnl["cogs"] == 16_700_000
        assert pnl["gross_profit"] == 26_300_000
        assert pnl["opex"] == 8_870_000
        # Pembelian aset (capex) and internal transfers must not reduce net profit
        assert pnl["outside_pnl"].get("capex") == -7_500_000
        assert pnl["outside_pnl"].get("transfer") == 0
    finally:
        store.close()


def test_evaluate_suite_no_wiki():
    dataset = load_dataset()
    subset = [
        s
        for s in dataset
        if s.id in {"cari_kategori_admin_bank", "refusal_stok_fisik_gudang"}
    ]
    store = build_eval_store(embedder=HashingEmbedder(), seed_wiki=False)
    try:
        wiki_pages = store.load_wiki_pages()
        wiki_sources = store.load_wiki_sources()
        assert len(wiki_pages) == 0
        assert len(wiki_sources) == 0

        report = evaluate_suite(
            scenarios=subset,
            store=store,
            llm=None,
            judge=None,
            embedder=HashingEmbedder(),
            mode="offline",
            seed_wiki=False,
        )
        assert len(report.scenarios) == 2
        assert report.overall_means.faithfulness >= 0.0
    finally:
        store.close()


def test_compute_means_empty():
    means = compute_means([])
    assert means.count == 0
    assert means.faithfulness == 0.0


def test_evaluate_suite_offline(tmp_path):
    dataset = load_dataset()
    # Run a representative subset across all 4 categories for fast test
    subset_ids = {
        "hitung_laba_rugi_2026_01",
        "cari_kategori_admin_bank",
        "catat_pengeluaran_baru",
        "refusal_stok_fisik_gudang",
    }
    subset = [s for s in dataset if s.id in subset_ids]
    assert len(subset) == 4

    store = build_eval_store(embedder=HashingEmbedder())
    try:
        report = evaluate_suite(
            scenarios=subset,
            store=store,
            llm=None,
            judge=None,
            embedder=HashingEmbedder(),
            mode="offline",
        )
        assert report.total_scenarios == 4
        assert report.overall_means.faithfulness >= 0.7
        assert report.overall_means.hallucination <= 0.3

        # Test report rendering
        md = render_markdown_report(report)
        assert "Evaluasi LLM/RAG Baseline" in md
        assert "Faithfulness" in md

        # Test writing reports
        json_path, md_path = write_reports(report, out_dir=tmp_path / "eval_out")
        assert json_path.exists() and md_path.exists()
    finally:
        store.close()
