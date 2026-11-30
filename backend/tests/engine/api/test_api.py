from __future__ import annotations

import json
import sqlite3
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api.v1.ctb.app import create_app
from app.api.v1.ctb.jobs import JobRegistry
from app.ledger.repository import add_chat_message, ensure_schema, save_review_items
from app.engine_settings import Settings
from app.ingestion.store import IngestStore
from app.observability.span_export import SCHEMA as SPANS_SCHEMA

PERIOD = "2026-01"
RUN = "close_test_1"
INGEST = "ingest_test_1"
PNL = {
    "revenue": 5_900_000,
    "cogs": 2_050_000,
    "gross_profit": 3_850_000,
    "opex": 2_550_000,
    "operating_profit": 1_300_000,
    "other_income": 10_000,
    "other_expense": 220_353,
    "tax": 500_000,
    "net_profit": 589_647,
    "by_category": {"Bahan Baku": 2_050_000},
    "outside_pnl": {"transfer": 0},
    "entries": 4,
}


def seed(path: Path) -> None:
    store = IngestStore(path)
    ensure_schema(store)
    connection = store.connection
    with store.lock, connection:
        connection.execute(
            "INSERT INTO documents VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "doc_bri",
                "hash_bri",
                "application/pdf",
                "mutasi",
                "BRI",
                "upload",
                str(path.parent / "bri.pdf"),
                "2026-02-01",
                "2026-02-01",
                INGEST,
            ),
        )
        connection.execute(
            "INSERT INTO documents VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "doc_policy",
                "hash_policy",
                "application/pdf",
                "policy",
                None,
                "upload",
                str(path.parent / "sop.pdf"),
                "2026-02-01",
                "2026-02-01",
                INGEST,
            ),
        )
        connection.executemany(
            "INSERT INTO bank_lines VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    "br1",
                    "doc_bri",
                    "BRI",
                    "2026-01-03",
                    "TRANSFER MASUK PENJUALAN",
                    "in",
                    2_500_000,
                    7_500_000,
                ),
                (
                    "br2",
                    "doc_bri",
                    "BRI",
                    "2026-01-05",
                    "IBIZ TO VENDOR MOCAF",
                    "out",
                    1_250_000,
                    6_250_000,
                ),
                (
                    "br3",
                    "doc_bri",
                    "BRI",
                    "2026-01-07",
                    "MPN IBIZ PAJAK",
                    "out",
                    500_000,
                    5_750_000,
                ),
            ],
        )
        connection.execute(
            "INSERT INTO statement_summaries VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "doc_bri",
                "BRI",
                "2026-01-01",
                "2026-01-31",
                5_000_000,
                1_750_000,
                2_500_000,
                5_750_000,
            ),
        )
        connection.execute(
            "INSERT INTO book_entries VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "cb1",
                "doc_bri",
                PERIOD,
                "BRI",
                "Sheet1",
                2,
                "2026-01-03",
                "Transfer penjualan",
                "Pendapatan Usaha (Penjualan Produk)",
                None,
                "in",
                2_500_000,
                7_500_000,
            ),
        )
        connection.execute(
            "INSERT INTO evidences VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "ev1",
                "doc_bri",
                "nota",
                "2026-01-24",
                200_000,
                0,
                200_000,
                None,
                "Katering Bu Sari",
                "rapat",
                "BNI",
                "BNI",
            ),
        )
        connection.execute(
            "INSERT INTO policy_documents VALUES (?, ?, ?, ?, ?, ?)",
            (
                "doc_policy",
                "SOP Uang Keluar",
                "# SOP\n\nBiaya admin bank masuk Biaya Admin Bank.",
                1,
                1,
                "2026-02-01",
            ),
        )
        connection.execute(
            "INSERT INTO policy_chunks (id, doc_id, title, section, ord, text, embedding, embed_model) "
            "VALUES (?, ?, ?, ?, ?, ?, NULL, NULL)",
            (
                "pc1",
                "doc_policy",
                "SOP Uang Keluar",
                "B. Kategori",
                1,
                "Biaya admin bank masuk Biaya Admin Bank.",
            ),
        )
        connection.execute(
            "INSERT INTO runs VALUES (?, ?, ?, ?, ?, ?)",
            (INGEST, PERIOD, "2026-02-01T03:00:00+00:00", 2, 2, 1),
        )
        connection.execute(
            "INSERT INTO issues VALUES (?, ?, ?, ?)",
            (INGEST, None, "statement_missing", "Bank Jago: belum ada mutasi 2026-01"),
        )
        connection.execute(
            "INSERT INTO closings VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                RUN,
                PERIOD,
                "2026-02-01T03:05:00+00:00",
                PNL["net_profit"],
                json.dumps(PNL),
                1,
                1,
                None,
                "Laba bersih Januari Rp589.647.",
            ),
        )
        connection.executemany(
            "INSERT INTO ledger_entries VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    "br1",
                    RUN,
                    PERIOD,
                    "2026-01-03",
                    "BRI",
                    "in",
                    2_500_000,
                    "Pendapatan Usaha (Penjualan Produk)",
                    "revenue",
                    "TRANSFER MASUK PENJUALAN",
                    "cash_report",
                    0.9,
                    "[]",
                    "br1",
                ),
                (
                    "br2",
                    RUN,
                    PERIOD,
                    "2026-01-05",
                    "BRI",
                    "out",
                    1_250_000,
                    "Bahan Baku",
                    "cogs",
                    "IBIZ TO VENDOR MOCAF",
                    "rule",
                    0.95,
                    "[]",
                    "br2",
                ),
                (
                    "br3",
                    RUN,
                    PERIOD,
                    "2026-01-07",
                    "BRI",
                    "out",
                    500_000,
                    "Pajak",
                    "tax",
                    "MPN IBIZ PAJAK",
                    "rule",
                    0.9,
                    "[]",
                    "br3",
                ),
                (
                    "ck1",
                    RUN,
                    PERIOD,
                    "2026-01-09",
                    "Kas Operasional",
                    "out",
                    150_000,
                    "Biaya-Operasional",
                    "opex",
                    "Beli kardus",
                    "cash_report",
                    0.85,
                    "[]",
                    None,
                ),
            ],
        )
        connection.execute(
            "INSERT INTO chat_entries VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "chat1",
                "2026-02-01",
                "2026-01-21",
                "Kas Operasional",
                "out",
                50_000,
                "beli galon",
                "Biaya-Operasional",
                0.8,
                "beli galon 50rb",
                "draft",
            ),
        )
    save_review_items(
        store,
        RUN,
        PERIOD,
        [
            {
                "id": "bank:br2",
                "date": "2026-01-05",
                "account": "BRI",
                "direction": "out",
                "amount": 1_250_000,
                "description": "IBIZ TO VENDOR MOCAF",
                "notes": ["mocaf"],
                "suggestion": "Bahan Baku",
                "confidence": 0.6,
                "reason": "uraian singkat",
            },
            {
                "id": "bank:br3",
                "date": "2026-01-07",
                "account": "BRI",
                "direction": "out",
                "amount": 500_000,
                "description": "MPN IBIZ PAJAK",
                "notes": [],
                "suggestion": "Pajak",
                "confidence": 0.7,
                "reason": "pola pajak",
            },
        ],
    )
    store.close()

    spans_path = path.parent / "spans.db"
    with sqlite3.connect(spans_path) as connection:
        connection.executescript(SPANS_SCHEMA)
        connection.executemany(
            "INSERT INTO spans VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    "0000000000000001",
                    "a" * 32,
                    RUN,
                    "close-the-books",
                    "CHAIN",
                    "2026-02-01T03:00:00.000+00:00",
                    "2026-02-01T03:00:01.500+00:00",
                    1500.0,
                    "ok",
                    json.dumps(
                        {
                            "ctb.run_id": RUN,
                            "ctb.flow": "closing",
                            "openinference.span.kind": "CHAIN",
                        }
                    ),
                ),
                (
                    "0000000000000002",
                    "a" * 32,
                    RUN,
                    "categorize_batch",
                    "LLM",
                    "2026-02-01T03:00:00.200+00:00",
                    "2026-02-01T03:00:01.000+00:00",
                    800.0,
                    "ok",
                    json.dumps(
                        {
                            "ctb.run_id": RUN,
                            "ctb.kind": "LLM",
                            "llm.model_name": "fake",
                            "llm.token_count.prompt": 100,
                            "llm.token_count.completion": 20,
                        }
                    ),
                ),
                (
                    "0000000000000003",
                    "a" * 32,
                    INGEST,
                    "close-the-books",
                    "CHAIN",
                    "2026-02-01T02:59:00.000+00:00",
                    "2026-02-01T02:59:00.400+00:00",
                    400.0,
                    "ok",
                    json.dumps(
                        {
                            "ctb.run_id": INGEST,
                            "ctb.flow": "ingestion",
                            "openinference.span.kind": "CHAIN",
                        }
                    ),
                ),
            ],
        )


@pytest.fixture
def client(tmp_path: Path):
    db = tmp_path / "ctb.db"
    seed(db)
    settings = Settings(
        db_path=str(db),
        spans_path=str(tmp_path / "spans.db"),
        packets_dir=str(tmp_path / "packets"),
        uploads_dir=str(tmp_path / "uploads"),
        checkpoints_path=str(tmp_path / "checkpoints.db"),
        auth_disabled=True,
        secret="test",
    )
    app = create_app(settings)
    with TestClient(app) as test_client:
        yield test_client


def test_health_and_periods(client):
    assert client.get("/api/health").json()["ok"] is True
    body = client.get("/api/periods").json()
    assert body["periods"] == [PERIOD]


def test_dashboard(client):
    body = client.get(f"/api/dashboard?period={PERIOD}").json()
    assert body["closing"]["run_id"] == RUN
    assert body["closing"]["status"] == "waiting_review"
    assert body["summary"]["net_profit"] == 589_647
    assert (
        body["summary"]["total_expenses"] == 2_050_000 + 2_550_000 + 220_353 + 500_000
    )
    assert body["cash"][0]["closing_balance"] == 5_750_000
    assert body["review"]["count"] == 2
    assert len(body["completeness"]["days"]) == 31
    assert body["completeness"]["missing_statements"][0]["account"] == "Bank Jago"
    assert body["spend_by_category"][0]["category"] == "Bahan Baku"
    assert body["runs"]["closing"]["tokens_in"] == 100
    assert body["runs"]["closing"]["duration_ms"] == 1500


def test_documents(client):
    listing = client.get("/api/documents").json()
    assert listing["count"] == 2
    detail = client.get("/api/documents/doc_bri").json()
    assert detail["document"]["doc_type"] == "mutasi"
    assert all(check["passed"] for check in detail["statement_checks"])
    policy = client.get("/api/documents/doc_policy").json()
    assert policy["policy"]["title"] == "SOP Uang Keluar"
    assert client.get("/api/documents/missing").status_code == 404


def test_ledger_filters_and_total(client):
    body = client.get(f"/api/ledger?period={PERIOD}&group=revenue").json()
    assert body["total"] == 1
    assert body["summary"]["total_in"] == 2_500_000
    assert body["rows"][0]["category"] == "Pendapatan Usaha (Penjualan Produk)"
    everything = client.get(f"/api/ledger?period={PERIOD}").json()
    assert everything["total"] == 4
    assert everything["summary"]["net"] == 600_000


def test_closings_and_review(client):
    rows = client.get("/api/closings").json()["closings"]
    assert rows[0]["run_id"] == RUN
    detail = client.get(f"/api/closings/{RUN}").json()
    assert detail["pnl"]["total_expenses"] == 5_320_353
    assert detail["review"]["pending"] == 2
    review = client.get(f"/api/closings/{RUN}/review").json()
    assert len(review["items"]) == 2
    assert review["can_resume"] is False
    refused = client.post(
        f"/api/closings/{RUN}/review", json={"answers": {"bank:br2": "Bahan Baku"}}
    )
    assert refused.status_code == 409


def test_trace(client):
    body = client.get(f"/api/runs/{RUN}/trace").json()
    assert len(body["spans"]) == 2
    assert body["totals"]["llm_calls"] == 1
    assert body["totals"]["tokens_in"] == 100
    assert body["totals"]["duration_ms"] == 1500


def test_bank_line_and_evidence(client):
    line = client.get("/api/bank-lines/br1").json()
    assert line["document"]["id"] == "doc_bri"
    assert line["ledger_entries"][0]["run_id"] == RUN
    evidence = client.get("/api/evidences/ev1").json()
    assert evidence["evidence"]["payee"] == "Katering Bu Sari"


def test_auth_login(tmp_path: Path):
    db = tmp_path / "auth.db"
    seed(db)
    settings = Settings(
        db_path=str(db),
        spans_path=str(tmp_path / "spans.db"),
        packets_dir=str(tmp_path / "packets"),
        uploads_dir=str(tmp_path / "uploads"),
        checkpoints_path=str(tmp_path / "checkpoints.db"),
        auth_disabled=False,
        ui_password="secret",
        secret="test",
    )
    app = create_app(settings)
    with TestClient(app) as test_client:
        assert test_client.get("/api/auth/me").status_code == 401
        assert (
            test_client.post("/api/auth/login", json={"password": "wrong"}).status_code
            == 401
        )
        ok = test_client.post("/api/auth/login", json={"password": "secret"})
        assert ok.status_code == 200
        assert ok.json()["role"] == "reviewer"
        assert test_client.get("/api/auth/me").json()["role"] == "reviewer"
        assert test_client.get("/api/dashboard").status_code == 200
        test_client.post("/api/auth/logout")
        assert test_client.get("/api/auth/me").status_code == 401


def test_chat_sessions_quota_and_settings(client):
    quota = client.get("/api/chat/quota").json()
    assert quota["daily"]["limit"] == 100_000 and quota["weekly"]["limit"] == 600_000
    session = client.post("/api/chat/sessions", json={"title": "Uji sesi"}).json()[
        "session"
    ]
    assert session["title"] == "Uji sesi"
    assert client.get(f"/api/chat/sessions/{session['id']}").json()["messages"] == []

    store = client.app.state.ctx.store
    add_chat_message(
        store,
        session["id"],
        "assistant",
        "jawaban",
        intent="hitung",
        payload={"answer": "jawaban", "session_id": session["id"]},
        tokens_in=120,
        tokens_out=30,
        usage_day=date.today().isoformat(),
    )
    detail = client.get(f"/api/chat/sessions/{session['id']}").json()
    assert len(detail["messages"]) == 1
    assert detail["messages"][0]["payload"]["answer"] == "jawaban"
    assert client.get("/api/chat/quota").json()["daily"]["used"] == 150

    settings = client.put(
        "/api/settings", json={"chat_daily_tokens": 10, "chat_weekly_tokens": 500}
    ).json()
    assert settings["chat"]["daily"]["limit"] == 10
    assert settings["chat"]["weekly"]["limit"] == 500
    blocked = client.post(
        "/api/chat", json={"message": "halo", "session_id": session["id"]}
    )
    assert blocked.status_code == 429
    assert client.get("/api/settings").json()["chat"]["daily"]["limit"] == 10

    renamed = client.patch(
        f"/api/chat/sessions/{session['id']}", json={"title": "Baru"}
    ).json()
    assert renamed["session"]["title"] == "Baru"
    assert client.delete(f"/api/chat/sessions/{session['id']}").status_code == 200
    assert client.get(f"/api/chat/sessions/{session['id']}").status_code == 404


def test_review_summary_counts_chat_drafts_and_review_items(client):
    body = client.get("/api/review/summary").json()
    assert body == {"review_items": 2, "chat_entries": 1, "total": 3}

    categories = client.get("/api/categories").json()["categories"]
    assert len(categories) == 23
    assert "Bahan Baku" in {row["name"] for row in categories}

    entries = client.get("/api/chat/entries?status=open").json()["entries"]
    assert [entry["id"] for entry in entries] == ["chat1"]

    client.post("/api/chat/entries/chat1/reject")
    after = client.get("/api/review/summary").json()
    assert after == {"review_items": 2, "chat_entries": 0, "total": 2}
    assert client.get("/api/chat/entries?status=open").json()["entries"] == []


def test_job_progress_stages():
    registry = JobRegistry()
    job = registry.create("ingest", {"period": "2026-01"})
    assert job["progress"] == {"done": 0, "total": 9, "percent": 0}
    registry.node(job["id"], "intake", {})
    registry.node(job["id"], "intake", {})
    assert registry.get(job["id"])["progress"] == {"done": 1, "total": 9, "percent": 11}
    registry.node(job["id"], "validate", {})
    assert registry.get(job["id"])["progress"]["percent"] == 22
    registry.update(job["id"], status="done")
    assert registry.get(job["id"])["progress"]["percent"] == 100


def test_wiki_endpoints_in_api(client):
    res = client.get("/api/wiki")
    assert res.status_code == 200
    assert "pages" in res.json()
    lint = client.post("/api/wiki/lint")
    assert lint.status_code == 200
    assert "ok" in lint.json()


def test_security_guards_auto_accept_and_prod_auth_disabled(tmp_path: Path):
    db = tmp_path / "sec.db"
    seed(db)
    with pytest.raises(RuntimeError, match="CTB_AUTH_DISABLED"):
        create_app(
            Settings(
                db_path=str(db),
                spans_path=str(tmp_path / "spans.db"),
                packets_dir=str(tmp_path / "packets"),
                uploads_dir=str(tmp_path / "uploads"),
                checkpoints_path=str(tmp_path / "checkpoints.db"),
                environment="production",
                auth_disabled=True,
                secret="test",
            )
        )

    app = create_app(
        Settings(
            db_path=str(db),
            spans_path=str(tmp_path / "spans.db"),
            packets_dir=str(tmp_path / "packets"),
            uploads_dir=str(tmp_path / "uploads"),
            checkpoints_path=str(tmp_path / "checkpoints.db"),
            auth_disabled=False,
            ui_password="rev",
            manager_password="mgr",
            secret="test",
        )
    )
    with TestClient(app) as tc:
        login = tc.post("/api/auth/login", json={"password": "mgr"})
        assert login.status_code == 200
        assert login.json()["role"] == "data_manager"
        forbidden = tc.post(
            "/api/closings", json={"period": PERIOD, "auto_accept": True}
        )
        assert forbidden.status_code == 403


def test_ingest_validates_extension_empty_and_size(client, monkeypatch, tmp_path):
    from app.api.v1.ctb import routes_ingest

    bad_ext = client.post(
        "/api/ingest",
        data={"period": PERIOD, "ocr": "false"},
        files={"files": ("malware.exe", b"MZ", "application/octet-stream")},
    )
    assert bad_ext.status_code == 400

    empty = client.post(
        "/api/ingest",
        data={"period": PERIOD, "ocr": "false"},
        files={"files": ("kosong.pdf", b"", "application/pdf")},
    )
    assert empty.status_code == 400

    monkeypatch.setattr(routes_ingest, "MAX_UPLOAD_BYTES", 100)
    too_big = client.post(
        "/api/ingest",
        data={"period": PERIOD, "ocr": "false"},
        files={"files": ("besar.pdf", b"x" * 256, "application/pdf")},
    )
    assert too_big.status_code == 413
    uploads_dir = Path(client.app.state.ctx.settings.uploads_dir)
    assert list(uploads_dir.iterdir()) == []


def test_chat_api_multi_turn_duplicate_and_concurrency_guard(client, monkeypatch):
    from app.api.v1.ctb import routes_chat

    # Disable live LLM/embedder from .env so test stays deterministic
    client.app.state.ctx._llm = None
    client.app.state.ctx._llm_attempted = True
    client.app.state.ctx._embedder = None
    client.app.state.ctx._embedder_attempted = True
    client.app.state.ctx._judge = None
    client.app.state.ctx._judge_attempted = True

    s = client.post("/api/chat/sessions", json={"title": "Multi"}).json()["session"]
    r1 = client.post(
        "/api/chat",
        json={"session_id": s["id"], "message": "Berapa laba bersih Januari 2026?"},
    )
    assert r1.status_code == 200
    assert r1.json()["period"] == "2026-01"

    r2 = client.post(
        "/api/chat",
        json={"session_id": s["id"], "message": "Kalau bahan bakunya berapa?"},
    )
    assert r2.status_code == 200
    assert r2.json()["period"] == "2026-01"
    assert r2.json()["facts"]["kategori"] == "Bahan Baku"

    # Duplicate via chat preserves possible_duplicate despite require_confirmation=True
    d1 = client.post(
        "/api/chat",
        json={
            "session_id": s["id"],
            "message": "beli kardus 95rb tanggal 15/01/2026",
        },
    )
    assert d1.status_code == 200
    assert d1.json()["entry"]["status"] == "draft"
    d2 = client.post(
        "/api/chat",
        json={
            "session_id": s["id"],
            "message": "bayar kardus 95rb tanggal 15/01/2026",
        },
    )
    assert d2.status_code == 200
    assert d2.json()["entry"]["status"] == "possible_duplicate"

    # Double-submit while same session is active returns 409
    routes_chat._ACTIVE_SESSIONS.add(s["id"])
    try:
        dup_submit = client.post(
            "/api/chat",
            json={"session_id": s["id"], "message": "halo"},
        )
        assert dup_submit.status_code == 409
    finally:
        routes_chat._ACTIVE_SESSIONS.discard(s["id"])
