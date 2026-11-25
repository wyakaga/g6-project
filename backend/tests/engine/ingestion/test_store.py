from __future__ import annotations

from app.ingestion.ocr import CachedOcrEngine, OcrPage, OcrWord
from app.ingestion.store import IngestStore

from .conftest import FakeOcrEngine


def minimal_state(run_id: str) -> dict:
    return {
        "run_id": run_id,
        "period": "2026-01",
        "inputs": [],
        "documents": [
            {
                "id": "doc_a",
                "hash": "a" * 64,
                "mime": "application/pdf",
                "doc_type": "mutasi",
                "account": "BRI",
                "source": "upload",
                "received_at": "t",
                "path": "x.pdf",
                "text": None,
            }
        ],
        "bank_lines": [
            {
                "id": "doc_a:1",
                "doc_id": "doc_a",
                "account": "BRI",
                "posted_at": "2026-01-01T00:00:00",
                "description": "x",
                "direction": "out",
                "amount": 10,
                "balance": 90,
            }
        ],
        "statement_summaries": [],
        "book_entries": [],
        "book_summaries": [],
        "evidences": [],
        "issues": [{"doc_id": None, "code": "c", "message": "m"}],
    }


def count(store: IngestStore, table: str) -> int:
    return store.connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def test_save_run_is_idempotent(tmp_path):
    with IngestStore(tmp_path / "ctb.db") as store:
        first = store.save_run(minimal_state("r1"))
        second = store.save_run(minimal_state("r2"))
        assert first["new_documents"] == 1
        assert second["new_documents"] == 0
        assert count(store, "documents") == 1
        assert count(store, "bank_lines") == 1
        assert count(store, "runs") == 2
        assert count(store, "issues") == 2


def test_ocr_cache_roundtrip(tmp_path):
    page = OcrPage(width=10, height=20, words=[OcrWord("Rp1.000", 1.0, 2.0, 3.0, 4.0)])
    with IngestStore(tmp_path / "ctb.db") as store:
        assert store.load_ocr("k") is None
        store.save_ocr("k", page)
        assert store.load_ocr("k") == page


def test_cached_engine_reads_once(tmp_path):
    engine = FakeOcrEngine()
    with IngestStore(tmp_path / "ctb.db") as store:
        cached = CachedOcrEngine(lambda: engine, store)
        first = cached.read(b"\xff\xd8 image")
        second = cached.read(b"\xff\xd8 image")
        assert first == second
        assert engine.calls == 1
        assert (cached.hits, cached.misses) == (1, 1)
