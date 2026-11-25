from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

from opentelemetry.sdk.trace.export import SpanExporter, SpanExportResult

SCHEMA = """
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
"""


def stamp(value: int) -> str:
    return datetime.fromtimestamp(value / 1_000_000_000, tz=timezone.utc).isoformat(
        timespec="milliseconds"
    )


def as_json(attributes: dict) -> str:
    return json.dumps(
        {k: v for k, v in attributes.items()}, ensure_ascii=False, default=str
    )


def span_rows(spans) -> list[tuple]:
    rows = []
    for span in spans:
        attrs = dict(span.attributes or {})
        rows.append(
            (
                format(span.context.span_id, "016x"),
                format(span.context.trace_id, "032x"),
                attrs.get("ctb.run_id"),
                span.name,
                attrs.get("ctb.kind") or attrs.get("openinference.span.kind"),
                stamp(span.start_time),
                stamp(span.end_time),
                round((span.end_time - span.start_time) / 1_000_000, 3),
                span.status.status_code.name.lower(),
                as_json(attrs),
            )
        )
    return rows


class SqliteSpanExporter(SpanExporter):
    def __init__(self, path: str | Path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.connection = sqlite3.connect(path, check_same_thread=False, timeout=10)
        with self.lock, self.connection:
            self.connection.executescript(SCHEMA)

    def export(self, spans) -> SpanExportResult:
        rows = span_rows(spans)
        try:
            with self.lock, self.connection:
                self.connection.executemany(
                    "INSERT OR REPLACE INTO spans VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    rows,
                )
            return SpanExportResult.SUCCESS
        except Exception:
            return SpanExportResult.FAILURE

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        return True

    def shutdown(self) -> None:
        with self.lock:
            self.connection.close()


class TableSpanExporter(SpanExporter):
    """Write spans into the engine store (SQLite or PostgreSQL)."""

    def __init__(self, store) -> None:
        self.store = store

    def export(self, spans) -> SpanExportResult:
        rows = span_rows(spans)
        try:
            with self.store.lock, self.store.connection:
                if self.store.dialect == "postgres":
                    self.store.connection.executemany(
                        """INSERT INTO spans
                           (span_id, trace_id, run_id, name, kind, started_at,
                            ended_at, duration_ms, status, attributes)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                           ON CONFLICT (span_id) DO UPDATE SET
                               trace_id = excluded.trace_id,
                               run_id = excluded.run_id,
                               name = excluded.name,
                               kind = excluded.kind,
                               started_at = excluded.started_at,
                               ended_at = excluded.ended_at,
                               duration_ms = excluded.duration_ms,
                               status = excluded.status,
                               attributes = excluded.attributes""",
                        rows,
                    )
                else:
                    self.store.connection.executemany(
                        "INSERT OR REPLACE INTO spans VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        rows,
                    )
            return SpanExportResult.SUCCESS
        except Exception:
            return SpanExportResult.FAILURE

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        return True

    def shutdown(self) -> None:
        return None
