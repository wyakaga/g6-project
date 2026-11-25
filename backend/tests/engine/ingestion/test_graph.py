from __future__ import annotations

from collections import Counter

from langgraph.checkpoint.memory import InMemorySaver

from app.ingestion.graph import build_graph
from app.ingestion.ocr import CachedOcrEngine
from app.ingestion.runner import collect_inputs, run_ingestion
from app.ingestion.store import IngestStore

from .conftest import FakeOcrEngine


def test_graph_nodes():
    nodes = set(build_graph().get_graph().nodes)
    assert {
        "intake",
        "parse_mutation",
        "parse_cash_report",
        "read_receipt",
        "parse_policy",
        "validate",
        "persist",
    } <= nodes


def test_end_to_end_without_ocr(px, dataset, embedder):
    out = run_ingestion(
        collect_inputs([dataset]),
        "2026-01",
        px=px,
        checkpointer=InMemorySaver(),
        run_id="r",
        embedder=embedder,
    )
    codes = Counter(i["code"] for i in out["issues"])
    assert codes == {
        "rejected": 1,
        "duplicate_file": 1,
        "scanned_pdf": 1,
        "ocr_unavailable": 1,
    }
    assert Counter(l["account"] for l in out["bank_lines"]) == {"BRI": 3}
    assert Counter(e["account"] for e in out["book_entries"]) == {"BRI": 3}
    assert out["evidences"] == []
    assert Counter(p["title"] for p in out["policy_chunks"]) == {
        "DRAFT SOP PENCATATAN UANG KELUAR": 3,
        "Q&A Contoh": 3,
    }


def test_end_to_end_with_ocr_and_store(px, dataset, tmp_path, embedder):
    engine = FakeOcrEngine()
    with IngestStore(tmp_path / "ctb.db") as store:
        ocr = CachedOcrEngine(lambda: engine, store)
        inputs = collect_inputs([dataset])
        out = run_ingestion(
            inputs,
            "2026-01",
            px=px,
            ocr=ocr,
            store=store,
            run_id="r1",
            embedder=embedder,
        )
        calls_after_first_run = engine.calls
        again = run_ingestion(
            inputs,
            "2026-01",
            px=px,
            ocr=ocr,
            store=store,
            run_id="r2",
            embedder=embedder,
        )

        codes = Counter(i["code"] for i in out["issues"])
        assert codes == {"rejected": 1, "duplicate_file": 1}
        assert Counter(l["account"] for l in out["bank_lines"]) == {"BRI": 3, "BNI": 3}
        assert len(out["evidences"]) == 2
        assert engine.calls == calls_after_first_run
        assert Counter(i["code"] for i in again["issues"]) == codes

        rows = dict(
            store.connection.execute(
                "SELECT 'bank_lines', COUNT(*) FROM bank_lines UNION ALL "
                "SELECT 'book_entries', COUNT(*) FROM book_entries UNION ALL "
                "SELECT 'evidences', COUNT(*) FROM evidences UNION ALL "
                "SELECT 'policy_chunks', COUNT(*) FROM policy_chunks UNION ALL "
                "SELECT 'documents', COUNT(*) FROM documents"
            ).fetchall()
        )
        assert rows == {
            "bank_lines": 6,
            "book_entries": 3,
            "evidences": 2,
            "policy_chunks": 6,
            "documents": 7,
        }
        stored = store.connection.execute(
            "SELECT COUNT(*), SUM(embedding IS NOT NULL) FROM policy_chunks"
        ).fetchone()
        assert stored == (6, 6)
        markdown = [
            r[0]
            for r in store.connection.execute("SELECT markdown FROM policy_documents")
        ]
        assert len(markdown) == 2 and all(m.startswith("# ") for m in markdown)
