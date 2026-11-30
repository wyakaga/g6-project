from __future__ import annotations

import json
import sqlite3
import uuid

from app.ingestion.store import IngestStore, now

SCHEMA = """
CREATE TABLE IF NOT EXISTS closings (
    run_id TEXT PRIMARY KEY,
    period TEXT NOT NULL,
    finished_at TEXT NOT NULL,
    net_profit INTEGER,
    pnl TEXT NOT NULL,
    invariants_passed INTEGER NOT NULL,
    verdict_passed INTEGER,
    packet_path TEXT,
    report TEXT
);
CREATE TABLE IF NOT EXISTS ledger_entries (
    id TEXT NOT NULL,
    run_id TEXT NOT NULL REFERENCES closings(run_id),
    period TEXT NOT NULL,
    date TEXT NOT NULL,
    account TEXT NOT NULL,
    direction TEXT NOT NULL CHECK (direction IN ('in', 'out')),
    amount INTEGER NOT NULL CHECK (amount >= 0),
    category TEXT NOT NULL,
    grp TEXT NOT NULL,
    description TEXT NOT NULL,
    category_source TEXT NOT NULL,
    confidence REAL NOT NULL,
    evidence_ids TEXT NOT NULL,
    bank_line_id TEXT,
    PRIMARY KEY (run_id, id)
);
CREATE TABLE IF NOT EXISTS category_rules (
    pattern TEXT PRIMARY KEY,
    category TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS chat_entries (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    date TEXT NOT NULL,
    account TEXT,
    direction TEXT NOT NULL CHECK (direction IN ('in', 'out')),
    amount INTEGER NOT NULL CHECK (amount > 0),
    description TEXT NOT NULL,
    category TEXT,
    confidence REAL,
    original_text TEXT NOT NULL,
    status TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS review_items (
    run_id TEXT NOT NULL,
    id TEXT NOT NULL,
    period TEXT NOT NULL,
    date TEXT,
    account TEXT,
    direction TEXT NOT NULL,
    amount INTEGER NOT NULL,
    description TEXT NOT NULL,
    notes TEXT NOT NULL,
    suggestion TEXT NOT NULL,
    confidence REAL NOT NULL,
    reason TEXT,
    status TEXT NOT NULL,
    answered_category TEXT,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (run_id, id)
);
CREATE INDEX IF NOT EXISTS idx_ledger_period ON ledger_entries(period);
CREATE INDEX IF NOT EXISTS idx_review_period ON review_items(period, status);
CREATE TABLE IF NOT EXISTS chat_sessions (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS chat_messages (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES chat_sessions(id),
    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content TEXT NOT NULL,
    intent TEXT,
    payload TEXT,
    tokens_in INTEGER NOT NULL DEFAULT 0,
    tokens_out INTEGER NOT NULL DEFAULT 0,
    usage_day TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('reviewer', 'data_steward', 'data_manager')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS spans (
    span_id TEXT PRIMARY KEY,
    trace_id TEXT NOT NULL,
    run_id TEXT,
    name TEXT NOT NULL,
    kind TEXT,
    started_at TEXT NOT NULL,
    ended_at TEXT NOT NULL,
    duration_ms REAL NOT NULL,
    status TEXT NOT NULL,
    attributes TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_spans_run ON spans(run_id);
CREATE INDEX IF NOT EXISTS idx_chat_messages_session ON chat_messages(session_id, created_at);
CREATE INDEX IF NOT EXISTS idx_chat_messages_day ON chat_messages(usage_day);
"""


def ensure_schema(store: IngestStore) -> None:
    with store.lock:
        store.connection.executescript(SCHEMA)


def rows(store: IngestStore, sql: str, params: tuple = ()) -> list[dict]:
    with store.lock:
        cursor = store.connection.execute(sql, params)
        names = [c[0] for c in cursor.description]
        return [dict(zip(names, r)) for r in cursor.fetchall()]


def load_period(store: IngestStore, period: str) -> dict:
    ensure_schema(store)
    like = f"{period}%"
    chat = [
        {
            "id": r["id"],
            "doc_id": None,
            "account": r["account"] or "Kas Operasional",
            "date": r["date"],
            "direction": r["direction"],
            "amount": r["amount"],
            "description": f"[chat] {r['description']}",
            "category": r["category"],
            "row": 0,
            "period": period,
        }
        for r in rows(
            store,
            "SELECT * FROM chat_entries WHERE date LIKE ? "
            "AND status IN ('pending', 'confirmed')",
            (like,),
        )
    ]
    return {
        "bank_lines": rows(
            store,
            "SELECT * FROM bank_lines WHERE posted_at LIKE ? ORDER BY account, id",
            (like,),
        ),
        "statement_summaries": rows(
            store,
            "SELECT * FROM statement_summaries WHERE period_start LIKE ? OR period_end LIKE ?",
            (like, like),
        ),
        "book_entries": rows(
            store,
            "SELECT * FROM book_entries WHERE period = ? ORDER BY account, row",
            (period,),
        )
        + chat,
        "evidences": rows(
            store, "SELECT * FROM evidences WHERE date LIKE ? OR date IS NULL", (like,)
        ),
        "rules": {
            r["pattern"]: r["category"]
            for r in rows(store, "SELECT * FROM category_rules")
        },
    }


def save_rules(store: IngestStore, rules: dict[str, str]) -> None:
    ensure_schema(store)
    with store.lock, store.connection:
        if store.dialect == "postgres":
            store.connection.executemany(
                """INSERT INTO category_rules (pattern, category, created_at) VALUES (?, ?, ?)
                   ON CONFLICT (pattern) DO UPDATE SET
                       category = excluded.category, created_at = excluded.created_at""",
                [(pattern, category, now()) for pattern, category in rules.items()],
            )
        else:
            store.connection.executemany(
                "INSERT OR REPLACE INTO category_rules VALUES (?, ?, ?)",
                [(pattern, category, now()) for pattern, category in rules.items()],
            )


def save_closing(store: IngestStore, state: dict) -> None:
    ensure_schema(store)
    pnl = state.get("pnl", {})
    invariants = state.get("invariants", [])
    verdict = state.get("verdict")
    with store.lock, store.connection:
        c = store.connection
        c.execute("DELETE FROM ledger_entries WHERE run_id = ?", (state["run_id"],))
        values = (
            state["run_id"],
            state["period"],
            now(),
            pnl.get("net_profit"),
            json.dumps(pnl),
            int(all(i["passed"] for i in invariants)),
            None if verdict is None else int(verdict["passed"]),
            state.get("packet_path"),
            state.get("report"),
        )
        if store.dialect == "postgres":
            c.execute(
                """INSERT INTO closings (run_id, period, finished_at, net_profit, pnl,
                                         invariants_passed, verdict_passed, packet_path, report)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT (run_id) DO UPDATE SET
                       period = excluded.period, finished_at = excluded.finished_at,
                       net_profit = excluded.net_profit, pnl = excluded.pnl,
                       invariants_passed = excluded.invariants_passed,
                       verdict_passed = excluded.verdict_passed,
                       packet_path = excluded.packet_path, report = excluded.report""",
                values,
            )
        else:
            c.execute(
                "INSERT OR REPLACE INTO closings VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                values,
            )
        c.executemany(
            "INSERT INTO ledger_entries VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    e["id"],
                    state["run_id"],
                    state["period"],
                    e["date"],
                    e["account"],
                    e["direction"],
                    e["amount"],
                    e["category"],
                    e["group"],
                    e["description"],
                    e["category_source"],
                    e["confidence"],
                    json.dumps(e["evidence_ids"]),
                    e["bank_line_id"],
                )
                for e in state.get("ledger", [])
            ],
        )


def save_review_items(
    store: IngestStore,
    run_id: str,
    period: str,
    items: list[dict],
    status: str = "pending",
) -> None:
    ensure_schema(store)
    if not items:
        return
    stamp = now()
    rows = [
        (
            run_id,
            i["id"],
            period,
            i.get("date"),
            i.get("account"),
            i["direction"],
            i["amount"],
            i["description"],
            json.dumps(i.get("notes") or []),
            i["suggestion"],
            i.get("confidence") or 0.0,
            i.get("reason"),
            status,
            None,
            stamp,
        )
        for i in items
    ]
    with store.lock, store.connection:
        if store.dialect == "postgres":
            store.connection.executemany(
                """INSERT INTO review_items
                   (run_id, id, period, date, account, direction, amount, description, notes,
                    suggestion, confidence, reason, status, answered_category, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT (run_id, id) DO UPDATE SET
                       period = excluded.period, date = excluded.date,
                       account = excluded.account, direction = excluded.direction,
                       amount = excluded.amount, description = excluded.description,
                       notes = excluded.notes, suggestion = excluded.suggestion,
                       confidence = excluded.confidence, reason = excluded.reason,
                       status = excluded.status,
                       answered_category = excluded.answered_category,
                       updated_at = excluded.updated_at""",
                rows,
            )
        else:
            store.connection.executemany(
                """INSERT OR REPLACE INTO review_items
                   (run_id, id, period, date, account, direction, amount, description, notes, suggestion,
                    confidence, reason, status, answered_category, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                rows,
            )


def answer_review_items(
    store: IngestStore, run_id: str, answers: dict[str, str]
) -> None:
    ensure_schema(store)
    stamp = now()
    with store.lock, store.connection:
        store.connection.executemany(
            "UPDATE review_items SET status = 'answered', answered_category = ?, updated_at = ? WHERE run_id = ? AND id = ?",
            [
                (category, stamp, run_id, item_id)
                for item_id, category in answers.items()
            ],
        )


def close_pending_review_items(store: IngestStore, run_id: str) -> None:
    ensure_schema(store)
    with store.lock, store.connection:
        store.connection.execute(
            "UPDATE review_items SET status = 'closed', updated_at = ? WHERE run_id = ? AND status = 'pending'",
            (now(), run_id),
        )


def close_period_review_items(store: IngestStore, period: str) -> None:
    ensure_schema(store)
    with store.lock, store.connection:
        store.connection.execute(
            "UPDATE review_items SET status = 'closed', updated_at = ? WHERE period = ? AND status = 'pending'",
            (now(), period),
        )


def review_items_for_run(store: IngestStore, run_id: str) -> list[dict]:
    ensure_schema(store)
    return rows(
        store,
        "SELECT * FROM review_items WHERE run_id = ? ORDER BY date, id",
        (run_id,),
    )


def pending_review_items(store: IngestStore, period: str | None = None) -> list[dict]:
    ensure_schema(store)
    if period:
        return rows(
            store,
            "SELECT * FROM review_items WHERE status = 'pending' AND period = ? "
            "ORDER BY date, id",
            (period,),
        )
    return rows(
        store,
        "SELECT * FROM review_items WHERE status = 'pending' ORDER BY period DESC, date, id",
    )


def chat_session_list(store: IngestStore) -> list[dict]:
    ensure_schema(store)
    return rows(
        store,
        """SELECT s.*, COUNT(m.id) AS message_count,
                                 COALESCE(SUM(m.tokens_in + m.tokens_out), 0) AS tokens
                          FROM chat_sessions s
                          LEFT JOIN chat_messages m ON m.session_id = s.id
                          GROUP BY s.id ORDER BY s.updated_at DESC""",
    )


def create_chat_session(store: IngestStore, title: str) -> dict:
    ensure_schema(store)
    session_id = "sess_" + uuid.uuid4().hex[:10]
    stamp = now()
    with store.lock, store.connection:
        store.connection.execute(
            "INSERT INTO chat_sessions VALUES (?, ?, ?, ?)",
            (session_id, title.strip()[:120] or "Chat baru", stamp, stamp),
        )
    return rows(store, "SELECT * FROM chat_sessions WHERE id = ?", (session_id,))[0]


def rename_chat_session(store: IngestStore, session_id: str, title: str) -> None:
    ensure_schema(store)
    with store.lock, store.connection:
        store.connection.execute(
            "UPDATE chat_sessions SET title = ?, updated_at = ? WHERE id = ?",
            (title.strip()[:120] or "Chat baru", now(), session_id),
        )


def delete_chat_session(store: IngestStore, session_id: str) -> None:
    ensure_schema(store)
    with store.lock, store.connection:
        store.connection.execute(
            "DELETE FROM chat_messages WHERE session_id = ?", (session_id,)
        )
        store.connection.execute(
            "DELETE FROM chat_sessions WHERE id = ?", (session_id,)
        )


def chat_session_messages(store: IngestStore, session_id: str) -> list[dict]:
    ensure_schema(store)
    # Tie-break on role so a question always renders above its answer when both
    # are stamped inside the same clock tick.
    return rows(
        store,
        (
            "SELECT * FROM chat_messages WHERE session_id = ? "
            "ORDER BY created_at, CASE role WHEN 'user' THEN 0 ELSE 1 END, id"
        ),
        (session_id,),
    )


def add_chat_message(
    store: IngestStore,
    session_id: str,
    role: str,
    content: str,
    *,
    intent: str | None = None,
    payload: dict | None = None,
    tokens_in: int = 0,
    tokens_out: int = 0,
    usage_day: str | None = None,
) -> dict:
    ensure_schema(store)
    message_id = "msg_" + uuid.uuid4().hex[:12]
    stamp = now()
    with store.lock, store.connection:
        store.connection.execute(
            "INSERT INTO chat_messages VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                message_id,
                session_id,
                role,
                content,
                intent,
                None if payload is None else json.dumps(payload, ensure_ascii=False),
                int(tokens_in),
                int(tokens_out),
                usage_day or stamp[:10],
                stamp,
            ),
        )
        store.connection.execute(
            "UPDATE chat_sessions SET updated_at = ? WHERE id = ?", (stamp, session_id)
        )
    return rows(store, "SELECT * FROM chat_messages WHERE id = ?", (message_id,))[0]


def get_chat_session(store: IngestStore, session_id: str) -> dict | None:
    ensure_schema(store)
    found = rows(store, "SELECT * FROM chat_sessions WHERE id = ?", (session_id,))
    return found[0] if found else None


def setting(store: IngestStore, key: str, default: str) -> str:
    ensure_schema(store)
    found = rows(store, "SELECT value FROM app_settings WHERE key = ?", (key,))
    return found[0]["value"] if found else default


def save_settings(store: IngestStore, values: dict[str, str]) -> None:
    ensure_schema(store)
    stamp = now()
    with store.lock, store.connection:
        if store.dialect == "postgres":
            store.connection.executemany(
                """INSERT INTO app_settings (key, value, updated_at) VALUES (?, ?, ?)
                   ON CONFLICT (key) DO UPDATE SET
                       value = excluded.value, updated_at = excluded.updated_at""",
                [(key, value, stamp) for key, value in values.items()],
            )
        else:
            store.connection.executemany(
                "INSERT OR REPLACE INTO app_settings VALUES (?, ?, ?)",
                [(key, value, stamp) for key, value in values.items()],
            )


def delete_settings(store: IngestStore, keys: list[str]) -> None:
    ensure_schema(store)
    with store.lock, store.connection:
        store.connection.executemany(
            "DELETE FROM app_settings WHERE key = ?", [(key,) for key in keys]
        )


def latest_closing(
    store: IngestStore, period: str | None = None, *, include_failed: bool = False
) -> dict | None:
    ensure_schema(store)
    gate = "" if include_failed else "invariants_passed = 1"
    if period:
        where = f"period = ? AND {gate}" if gate else "period = ?"
        found = rows(
            store,
            f"SELECT * FROM closings WHERE {where} ORDER BY finished_at DESC LIMIT 1",
            (period,),
        )
    else:
        where = f"WHERE {gate}" if gate else ""
        found = rows(
            store,
            f"SELECT * FROM closings {where} ORDER BY period DESC, finished_at DESC LIMIT 1",
        )
    return found[0] if found else None


def connect_readonly(path: str) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True)
