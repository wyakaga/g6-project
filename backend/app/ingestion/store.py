from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.rag.embedder import to_blob

from .ocr import OcrPage, OcrWord
from .state import IngestState

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY,
    period TEXT NOT NULL,
    finished_at TEXT NOT NULL,
    n_documents INTEGER NOT NULL,
    n_new_documents INTEGER NOT NULL,
    n_issues INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    hash TEXT NOT NULL UNIQUE,
    mime TEXT NOT NULL,
    doc_type TEXT NOT NULL,
    account TEXT,
    source TEXT NOT NULL,
    path TEXT,
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    last_run_id TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS bank_lines (
    id TEXT PRIMARY KEY,
    doc_id TEXT NOT NULL REFERENCES documents(id),
    account TEXT NOT NULL,
    posted_at TEXT NOT NULL,
    description TEXT NOT NULL,
    direction TEXT NOT NULL CHECK (direction IN ('in', 'out')),
    amount INTEGER NOT NULL CHECK (amount >= 0),
    balance INTEGER
);
CREATE TABLE IF NOT EXISTS statement_summaries (
    doc_id TEXT PRIMARY KEY REFERENCES documents(id),
    account TEXT NOT NULL,
    period_start TEXT,
    period_end TEXT,
    opening_balance INTEGER NOT NULL,
    total_out INTEGER NOT NULL,
    total_in INTEGER NOT NULL,
    closing_balance INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS book_entries (
    id TEXT PRIMARY KEY,
    doc_id TEXT NOT NULL REFERENCES documents(id),
    period TEXT NOT NULL,
    account TEXT NOT NULL,
    sheet TEXT NOT NULL,
    row INTEGER NOT NULL,
    date TEXT,
    description TEXT NOT NULL,
    category TEXT,
    counterparty TEXT,
    direction TEXT NOT NULL CHECK (direction IN ('in', 'out')),
    amount INTEGER NOT NULL CHECK (amount >= 0),
    balance INTEGER
);
CREATE TABLE IF NOT EXISTS book_summaries (
    doc_id TEXT NOT NULL REFERENCES documents(id),
    period TEXT NOT NULL,
    account TEXT NOT NULL,
    sheet TEXT NOT NULL,
    opening_balance INTEGER,
    PRIMARY KEY (doc_id, period)
);
CREATE TABLE IF NOT EXISTS evidences (
    id TEXT PRIMARY KEY,
    doc_id TEXT NOT NULL REFERENCES documents(id),
    kind TEXT NOT NULL,
    date TEXT,
    amount INTEGER,
    fee INTEGER,
    total INTEGER,
    payer TEXT,
    payee TEXT,
    note TEXT,
    channel TEXT,
    account TEXT
);
CREATE TABLE IF NOT EXISTS policy_documents (
    doc_id TEXT PRIMARY KEY REFERENCES documents(id),
    title TEXT NOT NULL,
    markdown TEXT NOT NULL,
    images_found INTEGER NOT NULL,
    images_described INTEGER NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS llm_cache (
    key TEXT PRIMARY KEY,
    model TEXT NOT NULL,
    text TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS policy_chunks (
    id TEXT PRIMARY KEY,
    doc_id TEXT NOT NULL REFERENCES documents(id),
    title TEXT NOT NULL,
    section TEXT,
    ord INTEGER NOT NULL,
    text TEXT NOT NULL,
    embedding BLOB,
    embed_model TEXT
);
CREATE TABLE IF NOT EXISTS issues (
    run_id TEXT NOT NULL REFERENCES runs(run_id),
    doc_id TEXT,
    code TEXT NOT NULL,
    message TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ocr_cache (
    image_hash TEXT PRIMARY KEY,
    width INTEGER NOT NULL,
    height INTEGER NOT NULL,
    words TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_bank_lines_doc ON bank_lines(doc_id);
CREATE INDEX IF NOT EXISTS idx_book_entries_doc_period ON book_entries(doc_id, period);
CREATE INDEX IF NOT EXISTS idx_issues_run ON issues(run_id);
"""


SCHEMA_POSTGRES = SCHEMA.replace("BLOB", "BYTEA")


class PgCursor:
    """Small cursor wrapper that exposes the sqlite3-style interface."""

    def __init__(self, cursor: Any) -> None:
        """Store the underlying psycopg cursor.

        Args:
            cursor: psycopg cursor.
        """
        self._cursor = cursor

    @property
    def description(self) -> Any:
        """Return the cursor description."""
        return self._cursor.description

    @property
    def rowcount(self) -> int:
        """Return the affected row count."""
        return self._cursor.rowcount

    def fetchone(self) -> Any:
        """Fetch one row."""
        return self._cursor.fetchone()

    def fetchall(self) -> Any:
        """Fetch all rows."""
        return self._cursor.fetchall()

    def __iter__(self) -> Any:
        """Iterate over result rows."""
        return iter(self._cursor)


class PgConnection:
    """Translate sqlite-style placeholders to psycopg parameters."""

    def __init__(self, connection: Any) -> None:
        """Store the underlying psycopg connection.

        Args:
            connection: psycopg connection.
        """
        self._connection = connection

    def execute(self, sql: str, params: tuple = ()) -> PgCursor:
        """Execute a statement with qmark placeholders.

        Args:
            sql: SQL statement using ``?`` placeholders.
            params: Statement parameters.

        Returns:
            Wrapped cursor.
        """
        return PgCursor(self._connection.execute(sql.replace("?", "%s"), params))

    def executemany(self, sql: str, rows: list[tuple]) -> PgCursor:
        """Execute a statement for many parameter sets.

        Args:
            sql: SQL statement using ``?`` placeholders.
            rows: Parameter rows.

        Returns:
            Wrapped cursor.
        """
        cursor = self._connection.cursor()
        cursor.executemany(sql.replace("?", "%s"), rows)
        return PgCursor(cursor)

    def executescript(self, script: str) -> None:
        """Execute a multi-statement SQL script.

        Args:
            script: SQL script.
        """
        for statement in script.split(";"):
            if statement.strip():
                self._connection.execute(statement)

    def __enter__(self) -> PgConnection:
        """Start an explicit transaction."""
        self._transaction = self._connection.transaction()
        self._transaction.__enter__()
        return self

    def __exit__(self, exc_type: Any, exc: Any, traceback: Any) -> None:
        """Commit or roll back the explicit transaction."""
        transaction = self._transaction
        self._transaction = None
        if transaction is not None:
            transaction.__exit__(exc_type, exc, traceback)

    def close(self) -> None:
        """Close the connection."""
        self._connection.close()


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class IngestStore:
    def __init__(self, path: str | Path) -> None:
        self.lock = threading.RLock()
        self.path = str(path)
        self.dialect = "sqlite"
        if self.path.startswith(("postgresql://", "postgres://")):
            import psycopg

            self.dialect = "postgres"
            self.connection = PgConnection(psycopg.connect(self.path, autocommit=True))
            with self.lock, self.connection:
                self.connection.executescript(SCHEMA_POSTGRES)
                self.connection.execute(
                    "ALTER TABLE policy_chunks ADD COLUMN IF NOT EXISTS embed_model TEXT"
                )
            return
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(path, check_same_thread=False)
        self.connection.execute("PRAGMA foreign_keys = ON")
        self.connection.executescript(SCHEMA)
        self._add_missing_columns("evidences", {"channel": "TEXT", "account": "TEXT"})
        self._add_missing_columns("policy_chunks", {"embed_model": "TEXT"})

    def _add_missing_columns(self, table: str, columns: dict[str, str]) -> None:
        existing = {
            row[1] for row in self.connection.execute(f"PRAGMA table_info({table})")
        }
        with self.connection:
            for name, kind in columns.items():
                if name not in existing:
                    self.connection.execute(
                        f"ALTER TABLE {table} ADD COLUMN {name} {kind}"
                    )

    def close(self) -> None:
        self.connection.close()

    def __enter__(self) -> IngestStore:
        return self

    def __exit__(self, *_) -> None:
        self.close()

    def known_document_ids(self, ids: list[str]) -> set[str]:
        if not ids:
            return set()
        marks = ",".join("?" * len(ids))
        rows = self.connection.execute(
            f"SELECT id FROM documents WHERE id IN ({marks})", ids
        )
        return {row[0] for row in rows}

    def save_run(self, state: IngestState) -> dict[str, int]:
        with self.lock:
            return self._save_run(state)

    def _save_run(self, state: IngestState) -> dict[str, int]:
        run_id, period = state["run_id"], state["period"]
        documents = state.get("documents", [])
        issues = state.get("issues", [])
        stamp = now()
        known = self.known_document_ids([d["id"] for d in documents])

        with self.connection:
            c = self.connection
            for d in documents:
                c.execute(
                    """INSERT INTO documents (id, hash, mime, doc_type, account, source, path,
                                              first_seen_at, last_seen_at, last_run_id)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                       ON CONFLICT(id) DO UPDATE SET
                           path = excluded.path, source = excluded.source,
                           last_seen_at = excluded.last_seen_at, last_run_id = excluded.last_run_id""",
                    (
                        d["id"],
                        d["hash"],
                        d["mime"],
                        d["doc_type"],
                        d["account"],
                        d["source"],
                        d["path"],
                        stamp,
                        stamp,
                        run_id,
                    ),
                )

            statement_docs = {line["doc_id"] for line in state.get("bank_lines", [])}
            statement_docs |= {
                s["doc_id"] for s in state.get("statement_summaries", [])
            }
            for doc_id in statement_docs:
                c.execute("DELETE FROM bank_lines WHERE doc_id = ?", (doc_id,))
                c.execute("DELETE FROM statement_summaries WHERE doc_id = ?", (doc_id,))
            c.executemany(
                "INSERT INTO bank_lines VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        l["id"],
                        l["doc_id"],
                        l["account"],
                        l["posted_at"],
                        l["description"],
                        l["direction"],
                        l["amount"],
                        l["balance"],
                    )
                    for l in state.get("bank_lines", [])
                ],
            )
            c.executemany(
                "INSERT INTO statement_summaries VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        s["doc_id"],
                        s["account"],
                        s["period_start"],
                        s["period_end"],
                        s["opening_balance"],
                        s["total_out"],
                        s["total_in"],
                        s["closing_balance"],
                    )
                    for s in state.get("statement_summaries", [])
                ],
            )

            book_docs = {e["doc_id"] for e in state.get("book_entries", [])}
            book_docs |= {s["doc_id"] for s in state.get("book_summaries", [])}
            for doc_id in book_docs:
                c.execute(
                    "DELETE FROM book_entries WHERE doc_id = ? AND period = ?",
                    (doc_id, period),
                )
                c.execute(
                    "DELETE FROM book_summaries WHERE doc_id = ? AND period = ?",
                    (doc_id, period),
                )
            c.executemany(
                "INSERT INTO book_entries VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        e["id"],
                        e["doc_id"],
                        period,
                        e["account"],
                        e["sheet"],
                        e["row"],
                        e["date"],
                        e["description"],
                        e["category"],
                        e["counterparty"],
                        e["direction"],
                        e["amount"],
                        e["balance"],
                    )
                    for e in state.get("book_entries", [])
                ],
            )
            c.executemany(
                "INSERT INTO book_summaries VALUES (?, ?, ?, ?, ?)",
                [
                    (
                        s["doc_id"],
                        s["period"],
                        s["account"],
                        s["sheet"],
                        s["opening_balance"],
                    )
                    for s in state.get("book_summaries", [])
                ],
            )

            c.executemany(
                """INSERT INTO evidences (id, doc_id, kind, date, amount, fee, total, payer, payee,
                                         note, channel, account)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(id) DO UPDATE SET
                       kind = excluded.kind, date = excluded.date, amount = excluded.amount,
                       fee = excluded.fee, total = excluded.total, payer = excluded.payer,
                       payee = excluded.payee, note = excluded.note,
                       channel = excluded.channel, account = excluded.account""",
                [
                    (
                        e["id"],
                        e["doc_id"],
                        e["kind"],
                        e["date"],
                        e["amount"],
                        e["fee"],
                        e["total"],
                        e["payer"],
                        e["payee"],
                        e["note"],
                        e.get("channel"),
                        e.get("account"),
                    )
                    for e in state.get("evidences", [])
                ],
            )

            policy_docs = {chunk["doc_id"] for chunk in state.get("policy_chunks", [])}
            policy_docs |= {p["doc_id"] for p in state.get("policy_documents", [])}
            for doc_id in policy_docs:
                c.execute("DELETE FROM policy_chunks WHERE doc_id = ?", (doc_id,))
            c.executemany(
                """INSERT INTO policy_chunks (id, doc_id, title, section, ord, text, embedding, embed_model)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                [
                    (
                        p["id"],
                        p["doc_id"],
                        p["title"],
                        p["section"],
                        p["order"],
                        p["text"],
                        to_blob(p["embedding"]) if p.get("embedding") else None,
                        p.get("embed_model"),
                    )
                    for p in state.get("policy_chunks", [])
                ],
            )
            c.executemany(
                """INSERT INTO policy_documents VALUES (?, ?, ?, ?, ?, ?)
                   ON CONFLICT(doc_id) DO UPDATE SET title = excluded.title, markdown = excluded.markdown,
                       images_found = excluded.images_found, images_described = excluded.images_described,
                       updated_at = excluded.updated_at""",
                [
                    (
                        p["doc_id"],
                        p["title"],
                        p["markdown"],
                        p["images_found"],
                        p["images_described"],
                        stamp,
                    )
                    for p in state.get("policy_documents", [])
                ],
            )

            new_documents = len({d["id"] for d in documents} - known)
            if self.dialect == "postgres":
                c.execute(
                    """INSERT INTO runs (run_id, period, finished_at, n_documents, n_new_documents, n_issues)
                       VALUES (?, ?, ?, ?, ?, ?)
                       ON CONFLICT (run_id) DO UPDATE SET
                           period = excluded.period, finished_at = excluded.finished_at,
                           n_documents = excluded.n_documents,
                           n_new_documents = excluded.n_new_documents,
                           n_issues = excluded.n_issues""",
                    (run_id, period, stamp, len(documents), new_documents, len(issues)),
                )
            else:
                c.execute(
                    "INSERT OR REPLACE INTO runs VALUES (?, ?, ?, ?, ?, ?)",
                    (run_id, period, stamp, len(documents), new_documents, len(issues)),
                )
            c.execute("DELETE FROM issues WHERE run_id = ?", (run_id,))
            c.executemany(
                "INSERT INTO issues VALUES (?, ?, ?, ?)",
                [(run_id, i["doc_id"], i["code"], i["message"]) for i in issues],
            )

        return {
            "documents": len(documents),
            "new_documents": new_documents,
            "issues": len(issues),
        }

    def load_llm(self, key: str) -> str | None:
        with self.lock:
            row = self.connection.execute(
                "SELECT text FROM llm_cache WHERE key = ?", (key,)
            ).fetchone()
        return row[0] if row else None

    def save_llm(self, key: str, model: str, text: str) -> None:
        with self.lock, self.connection:
            if self.dialect == "postgres":
                self.connection.execute(
                    """INSERT INTO llm_cache (key, model, text, created_at) VALUES (?, ?, ?, ?)
                       ON CONFLICT (key) DO UPDATE SET
                           model = excluded.model, text = excluded.text,
                           created_at = excluded.created_at""",
                    (key, model, text, now()),
                )
            else:
                self.connection.execute(
                    "INSERT OR REPLACE INTO llm_cache VALUES (?, ?, ?, ?)",
                    (key, model, text, now()),
                )

    def load_ocr(self, image_hash: str) -> OcrPage | None:
        with self.lock:
            row = self.connection.execute(
                "SELECT width, height, words FROM ocr_cache WHERE image_hash = ?",
                (image_hash,),
            ).fetchone()
        if row is None:
            return None
        width, height, words = row
        return OcrPage(
            width=width, height=height, words=[OcrWord(**w) for w in json.loads(words)]
        )

    def save_ocr(self, image_hash: str, page: OcrPage) -> None:
        words = json.dumps([w.__dict__ for w in page.words], ensure_ascii=False)
        with self.lock, self.connection:
            if self.dialect == "postgres":
                self.connection.execute(
                    """INSERT INTO ocr_cache (image_hash, width, height, words, created_at)
                       VALUES (?, ?, ?, ?, ?)
                       ON CONFLICT (image_hash) DO UPDATE SET
                           width = excluded.width, height = excluded.height,
                           words = excluded.words, created_at = excluded.created_at""",
                    (image_hash, page.width, page.height, words, now()),
                )
            else:
                self.connection.execute(
                    "INSERT OR REPLACE INTO ocr_cache VALUES (?, ?, ?, ?, ?)",
                    (image_hash, page.width, page.height, words, now()),
                )
