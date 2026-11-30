from __future__ import annotations

import calendar
import hashlib
import json
import math
import sqlite3
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from app.ledger.categories import CATEGORIES
from app.ledger.repository import (
    ensure_schema,
    latest_closing,
    pending_review_items,
    review_items_for_run,
    rows,
    setting,
)
from app.engine_settings import Settings
from app.ingestion.store import IngestStore

PNL_KEYS = (
    "revenue",
    "cogs",
    "gross_profit",
    "opex",
    "operating_profit",
    "other_income",
    "other_expense",
    "tax",
    "net_profit",
)


def month_days(period: str) -> list[str]:
    year, month = (int(part) for part in period.split("-"))
    return [
        f"{period}-{day:02d}"
        for day in range(1, calendar.monthrange(year, month)[1] + 1)
    ]


def parse_notes(value: str | None) -> list[str]:
    try:
        parsed = json.loads(value or "[]")
        return parsed if isinstance(parsed, list) else []
    except json.JSONDecodeError:
        return []


def periods(store: IngestStore) -> list[str]:
    found: set[str] = set()
    for sql in (
        "SELECT period FROM closings",
        "SELECT period FROM runs",
        "SELECT period FROM book_entries",
        "SELECT DISTINCT substr(posted_at, 1, 7) AS period FROM bank_lines",
        "SELECT period FROM review_items",
        "SELECT DISTINCT substr(date, 1, 7) AS period FROM chat_entries",
    ):
        try:
            found |= {r["period"] for r in rows(store, sql) if r["period"]}
        except sqlite3.OperationalError:
            continue
    return sorted(found, reverse=True)


def ledger_periods(store: IngestStore) -> list[str]:
    """Periods that actually have ledger or bank rows.

    Chat entries are intentionally excluded: a note recorded today must not put
    an empty month into the Ledger filter.
    """
    found: set[str] = set()
    for sql in (
        "SELECT DISTINCT substr(date, 1, 7) AS period FROM book_entries",
        "SELECT DISTINCT substr(posted_at, 1, 7) AS period FROM bank_lines",
    ):
        try:
            found |= {r["period"] for r in rows(store, sql) if r["period"]}
        except sqlite3.OperationalError:
            continue
    return sorted(found, reverse=True)


def document_graph(store: IngestStore) -> dict:
    """Build a document relationship graph.

    Nodes are ingested documents. Edges come from two real signals:
    a transaction that one document records and another document proves, and
    embedding similarity between policy documents.
    """
    docs = rows(
        store,
        "SELECT id, doc_type, path, account FROM documents ORDER BY doc_type, id",
    )
    nodes = {
        row["id"]: {
            "id": row["id"],
            "name": Path(row["path"]).name if row.get("path") else row["id"],
            "doc_type": row["doc_type"],
            "account": row.get("account"),
            "degree": 0,
        }
        for row in docs
    }
    edges: dict[tuple[str, str], dict] = {}

    def add_edge(left: str, right: str, kind: str) -> None:
        if left == right or left not in nodes or right not in nodes:
            return
        key = tuple(sorted((left, right)))
        if key in edges:
            edges[key]["weight"] += 1
            return
        edges[key] = {"source": key[0], "target": key[1], "kind": kind, "weight": 1}

    bank_doc = {
        row["id"]: row["doc_id"]
        for row in rows(store, "SELECT id, doc_id FROM bank_lines")
    }
    for entry in rows(
        store,
        "SELECT bank_line_id, evidence_ids FROM ledger_entries "
        "WHERE bank_line_id IS NOT NULL AND evidence_ids IS NOT NULL AND evidence_ids <> '[]'",
    ):
        source_doc = bank_doc.get(entry["bank_line_id"])
        if not source_doc:
            continue
        try:
            proof_docs = json.loads(entry["evidence_ids"] or "[]")
        except json.JSONDecodeError:
            continue
        if not isinstance(proof_docs, list):
            continue
        for doc_id in proof_docs:
            add_edge(source_doc, str(doc_id), "transaksi")

    vectors: dict[str, list[float]] = {}
    sums: dict[str, list[float]] = {}
    counts: dict[str, int] = {}
    try:
        from app.rag.embedder import cosine, from_blob

        for row in rows(
            store,
            "SELECT doc_id, embedding FROM policy_chunks WHERE embedding IS NOT NULL",
        ):
            vector = from_blob(row["embedding"])
            doc_id = row["doc_id"]
            total = sums.setdefault(doc_id, [0.0] * len(vector))
            for index, value in enumerate(vector):
                total[index] += value
            counts[doc_id] = counts.get(doc_id, 0) + 1
        for doc_id, total in sums.items():
            n = counts.get(doc_id) or 1
            vectors[doc_id] = [value / n for value in total]
        policy_ids = sorted(vectors)
        for i, left in enumerate(policy_ids):
            for right in policy_ids[i + 1 :]:
                similarity = cosine(vectors[left], vectors[right])
                if similarity >= 0.55:
                    add_edge(left, right, "mirip")
    except Exception:  # noqa: BLE001
        pass

    # Evidence matched by (date, amount) against book entries and bank lines: the
    # closing run already pairs them per transaction, this keeps the graph useful
    # for rows the ledger join cannot see (cash report rows, BRI statement rows).
    def keys_of(value, date_text) -> tuple[str, int] | None:
        if value is None or not date_text:
            return None
        try:
            amount = int(value)
        except (TypeError, ValueError):
            return None
        return (str(date_text)[:10], amount)

    entry_index: dict[tuple[str, int], set[str]] = {}
    for row in rows(store, "SELECT doc_id, date, amount FROM book_entries"):
        key = keys_of(row.get("amount"), row.get("date"))
        if key:
            entry_index.setdefault(key, set()).add(row["doc_id"])
    line_index: dict[tuple[str, int], set[str]] = {}
    for row in rows(store, "SELECT doc_id, posted_at, amount FROM bank_lines"):
        key = keys_of(row.get("amount"), row.get("posted_at"))
        if key:
            line_index.setdefault(key, set()).add(row["doc_id"])

    for row in rows(store, "SELECT doc_id, date, amount, total FROM evidences"):
        for value in (row.get("total"), row.get("amount")):
            key = keys_of(value, row.get("date"))
            if not key:
                continue
            for target in entry_index.get(key, set()) | line_index.get(key, set()):
                add_edge(row["doc_id"], target, "transaksi")
            if key in entry_index or key in line_index:
                break

    # Wikilink edges: the compiled wiki already stores outbound_links per page,
    # so SOP documents that reference each other show up as a "wiki" relationship.
    page_docs: dict[str, set[str]] = {}
    try:
        wiki_rows = rows(
            store, "SELECT slug, source_doc_ids, outbound_links FROM wiki_pages"
        )
    except Exception:  # noqa: BLE001
        wiki_rows = []
    for row in wiki_rows:
        try:
            doc_ids = json.loads(row.get("source_doc_ids") or "[]")
        except json.JSONDecodeError:
            doc_ids = []
        if isinstance(doc_ids, list):
            page_docs[row["slug"]] = {str(item) for item in doc_ids}
    for row in wiki_rows:
        try:
            targets = json.loads(row.get("outbound_links") or "[]")
        except json.JSONDecodeError:
            targets = []
        if not isinstance(targets, list):
            continue
        for source_doc in page_docs.get(row["slug"], set()):
            for target_slug in targets:
                for target_doc in page_docs.get(str(target_slug), set()):
                    add_edge(source_doc, target_doc, "wiki")

    for edge in edges.values():
        nodes[edge["source"]]["degree"] += 1
        nodes[edge["target"]]["degree"] += 1

    by_kind: dict[str, int] = {}
    for edge in edges.values():
        by_kind[edge["kind"]] = by_kind.get(edge["kind"], 0) + 1
    return {
        "nodes": list(nodes.values()),
        "edges": list(edges.values()),
        "stats": {"nodes": len(nodes), "edges": len(edges), "by_kind": by_kind},
    }


def eval_latest(store: IngestStore, settings: Settings) -> dict:
    """Return the newest evaluation report written by scripts/run_eval.py.

    The trace page shows these scores next to a run so a reader can see both the
    span-level detail and the quality baseline measured on the golden set.
    """
    folder = Path(settings.spans_path).parent / "eval"
    if not folder.exists():
        return {"available": False}
    reports = sorted(folder.glob("eval_report_*.json"))
    if not reports:
        return {"available": False}
    newest = reports[-1]
    try:
        payload = json.loads(newest.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {"available": False}
    scenarios = payload.get("scenarios") or []
    scored = []
    for item in scenarios:
        values = [
            (item.get(key) or {}).get("score", 0.0)
            for key in ("faithfulness", "answer_relevancy", "completeness")
        ]
        values.append(1.0 - ((item.get("hallucination") or {}).get("score") or 0.0))
        scored.append(
            {
                "id": item.get("scenario_id"),
                "category": item.get("category"),
                "question": item.get("question"),
                "score": round(sum(values) / len(values), 4),
                "faithfulness": (item.get("faithfulness") or {}).get("score"),
                "answer_relevancy": (item.get("answer_relevancy") or {}).get("score"),
                "hallucination": (item.get("hallucination") or {}).get("score"),
                "completeness": (item.get("completeness") or {}).get("score"),
            }
        )
    weakest = sorted(scored, key=lambda item: item["score"])[:3]
    return {
        "available": True,
        "file": newest.name,
        "created_at": payload.get("created_at"),
        "mode": payload.get("mode"),
        "model_info": payload.get("model_info"),
        "overall": payload.get("overall_means"),
        "by_category": payload.get("by_category"),
        "weakest": weakest,
        "scenarios": len(scenarios),
    }


def read_packet(closing: dict | None) -> dict | None:
    if not closing or not closing.get("packet_path"):
        return None
    path = Path(closing["packet_path"])
    file = path if path.is_file() else path / "packet.json"
    if not file.exists():
        return None
    try:
        packet = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    stored = packet.get("sha256")
    body = json.dumps(
        {k: v for k, v in packet.items() if k != "sha256"},
        ensure_ascii=False,
        indent=1,
        default=str,
    )
    packet["sha256_ok"] = (
        bool(stored) and hashlib.sha256(body.encode()).hexdigest() == stored
    )
    packet["_file"] = str(file)
    folder = file.parent
    packet["artifacts"] = (
        [
            {"name": child.name, "size": child.stat().st_size}
            for child in sorted(folder.iterdir())
            if child.is_file()
        ]
        if folder.exists()
        else []
    )
    return packet


def closing_status(row: dict | None, pending: int) -> str:
    if row is None:
        return "none"
    if row.get("net_profit") is None:
        return "incomplete"
    if not row.get("invariants_passed"):
        return "failed"
    if pending:
        return "waiting_review"
    return "final"


def pnl_of(row: dict | None) -> dict | None:
    if not row:
        return None
    try:
        value = json.loads(row.get("pnl") or "{}")
    except json.JSONDecodeError:
        value = {}
    return {key: int(value.get(key) or 0) for key in PNL_KEYS} | {
        "by_category": value.get("by_category") or {},
        "outside_pnl": value.get("outside_pnl") or {},
        "entries": value.get("entries") or 0,
    }


def pending_by_run(store: IngestStore) -> dict[str, int]:
    try:
        return {
            r["run_id"]: r["n"]
            for r in rows(
                store,
                "SELECT run_id, COUNT(*) AS n FROM review_items WHERE status = 'pending' GROUP BY run_id",
            )
        }
    except sqlite3.OperationalError:
        return {}


def spans_for(path: str, run_id: str | None = None) -> list[dict]:
    if not path or not Path(path).exists():
        return []
    sql = "SELECT * FROM spans"
    args: tuple = ()
    if run_id:
        sql += " WHERE run_id = ?"
        args = (run_id,)
    sql += " ORDER BY started_at, span_id"
    try:
        with closing(sqlite3.connect(path)) as connection:
            connection.row_factory = sqlite3.Row
            found = [dict(row) for row in connection.execute(sql, args)]
    except sqlite3.OperationalError:
        return []
    return _normalize_spans(found)


def spans_for_store(store: IngestStore, run_id: str | None = None) -> list[dict]:
    ensure_schema(store)
    sql = "SELECT * FROM spans"
    args: tuple = ()
    if run_id:
        sql += " WHERE run_id = ?"
        args = (run_id,)
    sql += " ORDER BY started_at, span_id"
    try:
        found = rows(store, sql, args)
    except Exception:
        return []
    return _normalize_spans(found)


def trace_runs(store: IngestStore) -> list[dict]:
    """List every run that has spans, including chat runs without a runs row.

    Args:
        store: The engine store.

    Returns:
        Run ids with their span count and last start time, newest first.
    """
    ensure_schema(store)
    try:
        return rows(
            store,
            "SELECT run_id, COUNT(*) AS spans, MAX(started_at) AS last_started "
            "FROM spans GROUP BY run_id ORDER BY last_started DESC",
        )
    except Exception:
        return []


def _normalize_spans(found: list[dict]) -> list[dict]:
    for span in found:
        span["kind"] = (span.get("kind") or "").upper()
        try:
            span["attributes"] = json.loads(span.get("attributes") or "{}")
        except json.JSONDecodeError:
            span["attributes"] = {}
    return found


def spans_for_best(store: IngestStore, settings: Settings, run_id: str) -> list[dict]:
    found = spans_for_store(store, run_id)
    if found:
        return found
    return spans_for(settings.spans_path, run_id)


def is_root(span: dict) -> bool:
    attrs = span.get("attributes", {})
    return bool(attrs.get("ctb.flow"))


def span_totals(spans: list[dict], settings: Settings) -> dict:
    roots = [s for s in spans if is_root(s)]
    llm = [s for s in spans if s.get("kind") == "LLM"]
    tokens_in = sum(
        int(s["attributes"].get("llm.token_count.prompt") or 0) for s in llm
    )
    tokens_cached = sum(
        int(s["attributes"].get("llm.token_count.prompt_details.cache_read") or 0)
        for s in llm
    )
    tokens_out = sum(
        int(s["attributes"].get("llm.token_count.completion") or 0) for s in llm
    )
    duration = max((s["duration_ms"] for s in (roots or spans)), default=None)
    cost, source, by_model = llm_cost(llm, settings)
    cache_hits = sum(
        1
        for s in llm
        if s["attributes"].get("ctb.cache_hit") in (True, "True", "true", 1)
    )
    return {
        "duration_ms": duration,
        "llm_calls": len(llm),
        "cache_hits": cache_hits,
        "tokens_in": tokens_in,
        "tokens_cached": tokens_cached,
        "tokens_out": tokens_out,
        "cost_usd": cost,
        "cost_source": source,
        "cost_by_model": by_model,
    }


def llm_cost(
    llm: list[dict], settings: Settings
) -> tuple[float | None, str | None, dict[str, float]]:
    """Price the LLM spans of one run, per model.

    Args:
        llm: LLM spans of the run.
        settings: Engine settings for the Phoenix endpoint and env fallback price.

    Returns:
        (total cost in USD, where the prices came from, cost per model name).
    """
    from app.observability.pricing import (
        ModelPrice,
        phoenix_prices,
        price_for,
        span_cost,
    )

    env_price = None
    if settings.llm_price_in is not None and settings.llm_price_out is not None:
        env_price = ModelPrice(
            "env", ".*", False, settings.llm_price_in, settings.llm_price_out, None
        )
    prices = (
        phoenix_prices(settings)
        if any(int(s["attributes"].get("llm.token_count.total") or 0) for s in llm)
        else []
    )
    total = 0.0
    sources: set[str] = set()
    by_model: dict[str, float] = {}
    for span in llm:
        attrs = span["attributes"]
        tokens_in = int(attrs.get("llm.token_count.prompt") or 0)
        tokens_cached = int(attrs.get("llm.token_count.prompt_details.cache_read") or 0)
        tokens_out = int(attrs.get("llm.token_count.completion") or 0)
        if not tokens_in and not tokens_out:
            continue
        model = str(attrs.get("llm.model_name") or "")
        price = price_for(model, prices)
        source = "phoenix"
        if price is None:
            price, source = env_price, "env"
        if price is None:
            sources.add("missing")
            continue
        cost = span_cost(tokens_in, tokens_cached, tokens_out, price)
        total += cost
        sources.add(source)
        by_model[model or "?"] = round(by_model.get(model or "?", 0.0) + cost, 6)
    if not sources:
        return (0.0, "cache", {}) if llm else (None, None, {})
    if sources == {"missing"}:
        return None, None, {}
    return round(total, 6), "+".join(sorted(sources)), by_model


JAKARTA = timezone(timedelta(hours=7))
TRUTHY = {True, "True", "true", 1, "1"}


def _jakarta_day(value: str | None) -> str | None:
    """Return the WIB calendar day of an ISO timestamp.

    Args:
        value: Timestamp as stored on a span.

    Returns:
        ``YYYY-MM-DD`` in WIB, or None when there is no timestamp.
    """
    if not value:
        return None
    try:
        stamp = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return str(value)[:10] or None
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp.astimezone(JAKARTA).date().isoformat()


def _percentile(values: list[float], fraction: float) -> float | None:
    """Return the nearest-rank percentile of a sample.

    Args:
        values: Raw measurements; order does not matter.
        fraction: Percentile as a fraction, e.g. 0.95.

    Returns:
        The percentile in the sample's unit, or None for an empty sample.
    """
    if not values:
        return None
    ordered = sorted(values)
    index = math.ceil(fraction * len(ordered)) - 1
    return round(ordered[max(0, min(len(ordered) - 1, index))], 1)


def frequent_questions(store: IngestStore, limit: int = 10) -> dict:
    """Count the chat questions users ask most often.

    Grouping is case-insensitive and ignores repeated whitespace and trailing
    punctuation; the first spelling seen wins as the display label.

    Args:
        store: The engine store.
        limit: How many questions to return.

    Returns:
        Totals plus the most frequent questions with their counts.
    """
    ensure_schema(store)
    try:
        found = rows(
            store,
            "SELECT content, created_at FROM chat_messages "
            "WHERE role = 'user' ORDER BY created_at",
        )
    except Exception:
        found = []
    counts: dict[str, int] = {}
    labels: dict[str, str] = {}
    total = 0
    for row in found:
        text = " ".join(str(row.get("content") or "").split()).strip()
        if not text:
            continue
        total += 1
        key = text.lower().rstrip(" ?!.")
        if not key:
            continue
        counts[key] = counts.get(key, 0) + 1
        labels.setdefault(key, text)
    ordered = sorted(
        counts.items(), key=lambda item: (-item[1], labels[item[0]].lower())
    )
    return {
        "total": total,
        "unique": len(counts),
        "top": [
            {"question": labels[key], "count": count} for key, count in ordered[:limit]
        ],
    }


def observability_summary(
    store: IngestStore, settings: Settings, days: int = 7
) -> dict:
    """Summarise mirrored spans, LLM usage, and chat questions in one payload.

    Args:
        store: The engine store holding spans and chat history.
        settings: Engine settings for pricing helpers.
        days: Length of the per-day window ending today (WIB).

    Returns:
        Counts, tokens, cost, latency, cache/error stats, a per-model table, a
        per-day series, and the most frequent chat questions.
    """
    spans = spans_for_store(store)
    llm = [span for span in spans if span.get("kind") == "LLM"]
    traces = {span.get("trace_id") for span in spans if span.get("trace_id")}
    runs = {span.get("run_id") for span in spans if span.get("run_id")}

    def attr(span: dict, key: str) -> int:
        return int(span["attributes"].get(key) or 0)

    tokens_in = sum(attr(span, "llm.token_count.prompt") for span in llm)
    tokens_cached = sum(
        attr(span, "llm.token_count.prompt_details.cache_read") for span in llm
    )
    tokens_out = sum(attr(span, "llm.token_count.completion") for span in llm)
    cost_usd, cost_source, cost_by_model = llm_cost(llm, settings)

    durations = [float(span.get("duration_ms") or 0) for span in llm]
    errors = [
        span
        for span in spans
        if str(span.get("status") or "").lower() in ("error", "failed")
    ]
    cache_hits = sum(
        1
        for span in llm
        if span["attributes"].get("ctb.cache_hit") in TRUTHY
        or span["attributes"].get("llm.cache_hit") in TRUTHY
    )

    models: dict[str, dict] = {}
    for span in llm:
        name = str(span["attributes"].get("llm.model_name") or "?")
        entry = models.setdefault(
            name,
            {
                "model": name,
                "calls": 0,
                "tokens_in": 0,
                "tokens_out": 0,
                "tokens_cached": 0,
                "cost_usd": cost_by_model.get(name),
            },
        )
        entry["calls"] += 1
        entry["tokens_in"] += attr(span, "llm.token_count.prompt")
        entry["tokens_out"] += attr(span, "llm.token_count.completion")
        entry["tokens_cached"] += attr(
            span, "llm.token_count.prompt_details.cache_read"
        )

    today = datetime.now(JAKARTA).date()
    daily: dict[str, dict] = {
        (today - timedelta(days=offset)).isoformat(): {
            "date": (today - timedelta(days=offset)).isoformat(),
            "calls": 0,
            "tokens_in": 0,
            "tokens_out": 0,
        }
        for offset in reversed(range(days))
    }
    for span in llm:
        bucket = daily.get(_jakarta_day(span.get("started_at")) or "")
        if bucket is None:
            continue
        bucket["calls"] += 1
        bucket["tokens_in"] += attr(span, "llm.token_count.prompt")
        bucket["tokens_out"] += attr(span, "llm.token_count.completion")

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "window_days": days,
        "traces": len(traces),
        "runs": len(runs),
        "spans": len(spans),
        "llm_calls": len(llm),
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
        "tokens_cached": tokens_cached,
        "cost_usd": cost_usd,
        "cost_source": cost_source,
        "cost_by_model": cost_by_model,
        "latency_ms": {
            "avg": round(sum(durations) / len(durations), 1) if durations else None,
            "p95": _percentile(durations, 0.95),
            "max": round(max(durations), 1) if durations else None,
        },
        "errors": len(errors),
        "error_spans": [
            {
                "name": span.get("name"),
                "kind": span.get("kind"),
                "run_id": span.get("run_id"),
                "started_at": span.get("started_at"),
                "status": span.get("status"),
            }
            for span in errors[:5]
        ],
        "cache_hits": cache_hits,
        "cache_hit_rate": round(cache_hits / len(llm), 4) if llm else None,
        "models": sorted(
            models.values(), key=lambda item: (-item["calls"], item["model"])
        ),
        "daily": list(daily.values()),
        "questions": frequent_questions(store),
    }


def review_summary(store: IngestStore) -> dict:
    """Count the items waiting for a human decision.

    Args:
        store: The engine store.

    Returns:
        Pending closing review items, open chat entries, and their total.
    """
    ensure_schema(store)
    closing_items = int(
        rows(
            store,
            "SELECT COUNT(*) AS n FROM review_items WHERE status = 'pending'",
        )[0]["n"]
        or 0
    )
    chat_items = int(
        rows(
            store,
            "SELECT COUNT(*) AS n FROM chat_entries "
            "WHERE status IN ('draft', 'possible_duplicate', 'pending')",
        )[0]["n"]
        or 0
    )
    return {
        "review_items": closing_items,
        "chat_entries": chat_items,
        "total": closing_items + chat_items,
    }


def latest_run(store: IngestStore, period: str | None) -> dict | None:
    if period:
        found = rows(
            store,
            "SELECT * FROM runs WHERE period = ? ORDER BY finished_at DESC LIMIT 1",
            (period,),
        )
    else:
        found = rows(store, "SELECT * FROM runs ORDER BY finished_at DESC LIMIT 1")
    return found[0] if found else None


def run_issues(store: IngestStore, run_id: str) -> list[dict]:
    return rows(
        store, "SELECT * FROM issues WHERE run_id = ? ORDER BY code, message", (run_id,)
    )


def cash_balances(store: IngestStore, period: str, closing: dict | None) -> list[dict]:
    cash: list[dict] = []
    seen: set[str] = set()
    for summary in rows(
        store,
        """SELECT * FROM statement_summaries
                                  WHERE period_start LIKE ? OR period_end LIKE ?
                                  ORDER BY closing_balance DESC""",
        (f"{period}%", f"{period}%"),
    ):
        if summary["account"] in seen:
            continue
        seen.add(summary["account"])
        cash.append(
            {
                "account": summary["account"],
                "opening_balance": summary["opening_balance"],
                "closing_balance": summary["closing_balance"],
                "as_of": summary["period_end"],
                "source": "statement_summary",
            }
        )
    opening = rows(
        store,
        """SELECT COALESCE(SUM(opening_balance), 0) AS opening FROM book_summaries
                             WHERE period = ? AND account = 'Kas Operasional'""",
        (period,),
    )
    kas_entries = rows(
        store,
        """SELECT COUNT(*) AS n FROM book_entries
                                 WHERE period = ? AND account = 'Kas Operasional'""",
        (period,),
    )
    if closing and (int(opening[0]["opening"]) or int(kas_entries[0]["n"])):
        movement = rows(
            store,
            """SELECT
                COALESCE(SUM(CASE WHEN direction = 'in' THEN amount ELSE 0 END), 0) AS total_in,
                COALESCE(SUM(CASE WHEN direction = 'out' THEN amount ELSE 0 END), 0) AS total_out
                FROM ledger_entries WHERE run_id = ? AND account = 'Kas Operasional'""",
            (closing["run_id"],),
        )
        start = int(opening[0]["opening"])
        net = int(movement[0]["total_in"]) - int(movement[0]["total_out"])
        cash.append(
            {
                "account": "Kas Operasional",
                "opening_balance": start,
                "closing_balance": start + net,
                "as_of": f"{period}-end",
                "source": "cash_report",
            }
        )
    return cash


def monthly_series(store: IngestStore, limit: int = 6) -> list[dict]:
    """Return one PnL point per period, newest last.

    Args:
        store: Engine store.
        limit: Maximum number of periods.

    Returns:
        Periods with revenue, cogs, opex, and net profit.
    """
    found = rows(
        store,
        "SELECT period, pnl, net_profit FROM closings "
        "WHERE invariants_passed = 1 ORDER BY period DESC, finished_at DESC",
    )
    seen: set[str] = set()
    points: list[dict] = []
    for row in found:
        period = row["period"]
        if period in seen:
            continue
        seen.add(period)
        try:
            pnl = json.loads(row.get("pnl") or "{}")
        except json.JSONDecodeError:
            pnl = {}
        points.append(
            {
                "period": period,
                "revenue": int(pnl.get("revenue") or 0),
                "cogs": int(pnl.get("cogs") or 0),
                "opex": int(pnl.get("opex") or 0),
                "net_profit": int(row.get("net_profit") or 0),
            }
        )
    return sorted(points, key=lambda point: point["period"])[-limit:]


def dashboard(store: IngestStore, settings: Settings, period: str | None) -> dict:
    all_periods = periods(store)
    closing = latest_closing(store, period)
    if period is None:
        period = (
            closing["period"] if closing else (all_periods[0] if all_periods else None)
        )
    if closing and period and closing["period"] != period:
        closing = None
    pending = pending_review_items(store, period) if period else []
    packet = read_packet(closing)
    pnl = pnl_of(closing)
    status = closing_status(closing, len(pending))
    summary = None
    if pnl is not None:
        summary = pnl | {
            "total_income": pnl["revenue"] + pnl["other_income"],
            "total_expenses": pnl["cogs"]
            + pnl["opex"]
            + pnl["other_expense"]
            + pnl["tax"],
        }

    spend: list[dict] = []
    if closing:
        spend = rows(
            store,
            """SELECT category, grp AS "group", SUM(amount) AS total, COUNT(*) AS count
                               FROM ledger_entries
                               WHERE run_id = ? AND direction = 'out' AND grp != 'transfer'
                               GROUP BY category, grp ORDER BY total DESC""",
            (closing["run_id"],),
        )

    days = []
    if period:
        entry_counts: dict[str, int] = {}
        chat_counts: dict[str, int] = {}
        if closing:
            entry_counts = {
                r["date"]: r["n"]
                for r in rows(
                    store,
                    "SELECT date, COUNT(*) AS n FROM ledger_entries WHERE run_id = ? GROUP BY date",
                    (closing["run_id"],),
                )
            }
        else:
            entry_counts = {
                r["date"]: r["n"]
                for r in rows(
                    store,
                    "SELECT date, COUNT(*) AS n FROM book_entries WHERE period = ? AND date IS NOT NULL "
                    "GROUP BY date",
                    (period,),
                )
            }
        chat_counts = {
            r["date"]: r["n"]
            for r in rows(
                store,
                "SELECT date, COUNT(*) AS n FROM chat_entries WHERE date LIKE ? "
                "AND status != 'rejected' GROUP BY date",
                (f"{period}%",),
            )
        }
        for day in month_days(period):
            entries = entry_counts.get(day, 0)
            chats = chat_counts.get(day, 0)
            days.append(
                {
                    "date": day,
                    "entries": entries,
                    "chat_entries": chats,
                    "has_data": entries + chats > 0,
                }
            )

    ingest = latest_run(store, period) if period else latest_run(store, None)
    ingest_issues = run_issues(store, ingest["run_id"]) if ingest else []
    missing: list[dict] = []
    seen_accounts: set[str] = set()
    for issue in ingest_issues:
        if issue["code"] == "statement_missing":
            account = issue["message"].split(":", 1)[0]
            if account not in seen_accounts:
                seen_accounts.add(account)
                missing.append({"account": account, "message": issue["message"]})
    if period:
        book_accounts = {
            r["account"]
            for r in rows(
                store,
                "SELECT DISTINCT account FROM book_entries WHERE period = ? AND account != 'Kas Operasional'",
                (period,),
            )
        }
        summarized = {
            r["account"]
            for r in rows(
                store,
                "SELECT DISTINCT account FROM statement_summaries WHERE period_start LIKE ? OR period_end LIKE ?",
                (f"{period}%", f"{period}%"),
            )
        }
        for account in sorted(book_accounts - summarized - seen_accounts):
            missing.append(
                {
                    "account": account,
                    "message": f"{account}: ada catatan kas tapi belum ada mutasi bank untuk {period}",
                }
            )

    closing_spans = (
        spans_for_best(store, settings, closing["run_id"]) if closing else []
    )
    ingest_spans = spans_for_best(store, settings, ingest["run_id"]) if ingest else []
    return {
        "period": period,
        "periods": all_periods,
        "closing": None
        if closing is None
        else {
            "run_id": closing["run_id"],
            "period": closing["period"],
            "finished_at": closing["finished_at"],
            "net_profit": closing["net_profit"],
            "status": status,
            "invariants_passed": bool(closing["invariants_passed"]),
            "verdict_passed": None
            if closing["verdict_passed"] is None
            else bool(closing["verdict_passed"]),
            "report": closing["report"],
            "packet_sha256": (packet or {}).get("sha256"),
            "packet_sha256_ok": (packet or {}).get("sha256_ok"),
        },
        "summary": summary,
        "monthly": monthly_series(store),
        "cash": cash_balances(store, period, closing) if period else [],
        "spend_by_category": spend,
        "review": {
            "count": len(pending),
            "items": [
                {
                    "id": i["id"],
                    "run_id": i["run_id"],
                    "date": i["date"],
                    "account": i["account"],
                    "direction": i["direction"],
                    "amount": i["amount"],
                    "description": i["description"],
                    "suggestion": i["suggestion"],
                    "confidence": i["confidence"],
                    "reason": i["reason"],
                }
                for i in pending[:8]
            ],
        },
        "completeness": {
            "days": days,
            "missing_statements": missing,
            "issues_by_code": {
                code: n
                for code, n in (
                    (r["code"], r["n"])
                    for r in rows(
                        store,
                        "SELECT code, COUNT(*) AS n FROM issues WHERE run_id = ? GROUP BY code",
                        (ingest["run_id"],),
                    )
                )
            }
            if ingest
            else {},
        },
        "runs": {
            "ingestion": None
            if ingest is None
            else {
                "run_id": ingest["run_id"],
                "finished_at": ingest["finished_at"],
                "documents": ingest["n_documents"],
                "new_documents": ingest["n_new_documents"],
                "issues": ingest["n_issues"],
            }
            | span_totals(ingest_spans, settings),
            "closing": None
            if closing is None
            else {
                "run_id": closing["run_id"],
                "finished_at": closing["finished_at"],
                "net_profit": closing["net_profit"],
            }
            | span_totals(closing_spans, settings),
        },
    }


DOC_COUNTS = """
    (SELECT COUNT(*) FROM issues i WHERE i.doc_id = d.id) AS issue_count,
    (SELECT COUNT(*) FROM bank_lines b WHERE b.doc_id = d.id) AS n_bank_lines,
    (SELECT COUNT(*) FROM book_entries e WHERE e.doc_id = d.id) AS n_book_entries,
    (SELECT COUNT(*) FROM evidences e WHERE e.doc_id = d.id) AS n_evidences,
    (SELECT COUNT(*) FROM policy_chunks c WHERE c.doc_id = d.id) AS n_chunks
"""


def document_list(
    store: IngestStore,
    doc_type: str | None,
    account: str | None,
    period: str | None,
    with_issues: bool | None,
    query: str | None,
) -> list[dict]:
    sql = f"""SELECT d.*, r.period AS last_period, {DOC_COUNTS}
              FROM documents d LEFT JOIN runs r ON r.run_id = d.last_run_id WHERE 1 = 1"""
    args: list = []
    if doc_type:
        sql += " AND d.doc_type = ?"
        args.append(doc_type)
    if account:
        sql += " AND d.account = ?"
        args.append(account)
    if period:
        sql += " AND r.period = ?"
        args.append(period)
    if query:
        sql += " AND (lower(d.id) LIKE ? OR lower(coalesce(d.path, '')) LIKE ?)"
        args += [f"%{query.lower()}%", f"%{query.lower()}%"]
    sql += " ORDER BY d.last_seen_at DESC, d.id"
    found = rows(store, sql, tuple(args))
    if with_issues is not None:
        found = [d for d in found if (d["issue_count"] > 0) == with_issues]
    for document in found:
        document["name"] = (
            Path(document["path"]).name if document.get("path") else document["id"]
        )
    return found


def document_detail(store: IngestStore, doc_id: str) -> dict | None:
    found = rows(
        store,
        f"SELECT d.*, r.period AS last_period, {DOC_COUNTS} FROM documents d "
        f"LEFT JOIN runs r ON r.run_id = d.last_run_id WHERE d.id = ?",
        (doc_id,),
    )
    if not found:
        return None
    document = found[0]
    document["name"] = (
        Path(document["path"]).name if document.get("path") else document["id"]
    )
    detail: dict = {
        "document": document,
        "issues": rows(
            store, "SELECT * FROM issues WHERE doc_id = ? ORDER BY code", (doc_id,)
        ),
        "bank_lines": rows(
            store,
            "SELECT * FROM bank_lines WHERE doc_id = ? ORDER BY posted_at, id",
            (doc_id,),
        ),
        "book_entries": rows(
            store,
            "SELECT * FROM book_entries WHERE doc_id = ? ORDER BY sheet, row",
            (doc_id,),
        ),
        "book_summaries": rows(
            store, "SELECT * FROM book_summaries WHERE doc_id = ?", (doc_id,)
        ),
        "evidences": rows(store, "SELECT * FROM evidences WHERE doc_id = ?", (doc_id,)),
        "policy": None,
        "policy_chunks": [],
    }
    summary = rows(
        store, "SELECT * FROM statement_summaries WHERE doc_id = ?", (doc_id,)
    )
    if summary:
        statement = summary[0]
        parsed_out = sum(
            line["amount"]
            for line in detail["bank_lines"]
            if line["direction"] == "out"
        )
        parsed_in = sum(
            line["amount"] for line in detail["bank_lines"] if line["direction"] == "in"
        )
        closing = statement["opening_balance"] + parsed_in - parsed_out
        detail["statement_summary"] = statement
        detail["statement_checks"] = [
            {
                "name": "total_out",
                "expected": statement["total_out"],
                "actual": parsed_out,
                "passed": statement["total_out"] == parsed_out,
            },
            {
                "name": "total_in",
                "expected": statement["total_in"],
                "actual": parsed_in,
                "passed": statement["total_in"] == parsed_in,
            },
            {
                "name": "closing_balance",
                "expected": statement["closing_balance"],
                "actual": closing,
                "passed": statement["closing_balance"] == closing,
            },
        ]
    policy = rows(store, "SELECT * FROM policy_documents WHERE doc_id = ?", (doc_id,))
    if policy:
        detail["policy"] = policy[0]
        detail["policy_chunks"] = rows(
            store,
            "SELECT id, doc_id, title, section, ord, text, embed_model, length(embedding) AS embedding_bytes "
            "FROM policy_chunks WHERE doc_id = ? ORDER BY ord",
            (doc_id,),
        )
    return detail


def ledger_query(
    store: IngestStore,
    *,
    run_id: str | None,
    period: str | None,
    account: str | None,
    category: str | None,
    direction: str | None,
    source: str | None,
    group: str | None,
    query: str | None,
    min_confidence: float | None,
    max_confidence: float | None,
    limit: int,
    offset: int,
) -> dict:
    closing = None
    if run_id:
        found = rows(store, "SELECT * FROM closings WHERE run_id = ?", (run_id,))
        closing = found[0] if found else None
    else:
        closing = latest_closing(store, period)
    if closing is None:
        return {
            "run_id": run_id,
            "period": period,
            "rows": [],
            "total": 0,
            "offset": offset,
            "limit": limit,
            "summary": {"count": 0, "total_in": 0, "total_out": 0, "net": 0},
            "options": {"categories": [], "accounts": [], "sources": [], "groups": []},
        }
    where = "run_id = ?"
    args: list = [closing["run_id"]]
    for column, value in (
        ("account", account),
        ("category", category),
        ("direction", direction),
        ("category_source", source),
        ("grp", group),
    ):
        if value:
            where += f" AND {column} = ?"
            args.append(value)
    if query:
        where += " AND lower(description) LIKE ?"
        args.append(f"%{query.lower()}%")
    if min_confidence is not None:
        where += " AND confidence >= ?"
        args.append(min_confidence)
    if max_confidence is not None:
        where += " AND confidence <= ?"
        args.append(max_confidence)
    total = rows(
        store,
        f"SELECT COUNT(*) AS n, "
        f"COALESCE(SUM(CASE WHEN direction = 'in' THEN amount ELSE 0 END), 0) AS total_in, "
        f"COALESCE(SUM(CASE WHEN direction = 'out' THEN amount ELSE 0 END), 0) AS total_out "
        f"FROM ledger_entries WHERE {where}",
        tuple(args),
    )[0]
    found = rows(
        store,
        f"SELECT * FROM ledger_entries WHERE {where} ORDER BY date, id LIMIT ? OFFSET ?",
        tuple(args + [limit, offset]),
    )
    for entry in found:
        entry["evidence_ids"] = json.loads(entry.get("evidence_ids") or "[]")
    options = {
        "categories": [
            r["category"]
            for r in rows(
                store,
                "SELECT DISTINCT category FROM ledger_entries WHERE run_id = ? ORDER BY category",
                (closing["run_id"],),
            )
        ],
        "accounts": [
            r["account"]
            for r in rows(
                store,
                "SELECT DISTINCT account FROM ledger_entries WHERE run_id = ? ORDER BY account",
                (closing["run_id"],),
            )
        ],
        "sources": [
            r["category_source"]
            for r in rows(
                store,
                "SELECT DISTINCT category_source FROM ledger_entries WHERE run_id = ? ORDER BY category_source",
                (closing["run_id"],),
            )
        ],
        "groups": [
            r["grp"]
            for r in rows(
                store,
                "SELECT DISTINCT grp FROM ledger_entries WHERE run_id = ? ORDER BY grp",
                (closing["run_id"],),
            )
        ],
    }
    return {
        "run_id": closing["run_id"],
        "period": closing["period"],
        "rows": found,
        "total": total["n"],
        "offset": offset,
        "limit": limit,
        "summary": {
            "count": total["n"],
            "total_in": total["total_in"],
            "total_out": total["total_out"],
            "net": total["total_in"] - total["total_out"],
        },
        "options": options,
    }


def runs_list(store: IngestStore, period: str | None) -> list[dict]:
    sql = """SELECT r.*, (SELECT COUNT(*) FROM documents d WHERE d.last_run_id = r.run_id) AS n_documents_now
             FROM runs r"""
    args: tuple = ()
    if period:
        sql += " WHERE r.period = ?"
        args = (period,)
    sql += " ORDER BY r.finished_at DESC"
    found = rows(store, sql, args)
    for run in found:
        run["issues_by_code"] = {
            r["code"]: r["n"]
            for r in rows(
                store,
                "SELECT code, COUNT(*) AS n FROM issues WHERE run_id = ? GROUP BY code",
                (run["run_id"],),
            )
        }
    return found


def run_detail(store: IngestStore, run_id: str) -> dict | None:
    found = rows(store, "SELECT * FROM runs WHERE run_id = ?", (run_id,))
    if not found:
        return None
    documents = rows(
        store,
        f"SELECT d.*, {DOC_COUNTS} FROM documents d WHERE d.last_run_id = ? "
        f"ORDER BY d.doc_type, d.id",
        (run_id,),
    )
    for document in documents:
        document["name"] = (
            Path(document["path"]).name if document.get("path") else document["id"]
        )
    return {
        "run": found[0],
        "issues": run_issues(store, run_id),
        "documents": documents,
    }


def closings_list(store: IngestStore) -> list[dict]:
    pending = pending_by_run(store)
    found = rows(store, "SELECT * FROM closings ORDER BY period DESC, finished_at DESC")
    result = [
        {
            "run_id": row["run_id"],
            "period": row["period"],
            "finished_at": row["finished_at"],
            "net_profit": row["net_profit"],
            "invariants_passed": bool(row["invariants_passed"]),
            "verdict_passed": None
            if row["verdict_passed"] is None
            else bool(row["verdict_passed"]),
            "status": closing_status(row, pending.get(row["run_id"], 0)),
            "pending_review": pending.get(row["run_id"], 0),
        }
        for row in found
    ]
    known = {row["run_id"] for row in found}
    for run_id, count in pending.items():
        if run_id in known:
            continue
        items = rows(
            store, "SELECT period FROM review_items WHERE run_id = ? LIMIT 1", (run_id,)
        )
        result.append(
            {
                "run_id": run_id,
                "period": items[0]["period"] if items else None,
                "finished_at": None,
                "net_profit": None,
                "invariants_passed": None,
                "verdict_passed": None,
                "status": "waiting_review",
                "pending_review": count,
            }
        )
    return result


def closing_detail(store: IngestStore, run_id: str) -> dict | None:
    found = rows(store, "SELECT * FROM closings WHERE run_id = ?", (run_id,))
    closing = found[0] if found else None
    items = review_items_for_run(store, run_id)
    if closing is None and not items:
        return None
    packet = read_packet(closing)
    pending = sum(1 for item in items if item["status"] == "pending")
    period = closing["period"] if closing else items[0]["period"]
    transactions = (packet or {}).get("transactions") or []
    issues = (packet or {}).get("issues") or []
    pnl = pnl_of(closing)
    if pnl is not None:
        pnl = pnl | {
            "total_income": pnl["revenue"] + pnl["other_income"],
            "total_expenses": pnl["cogs"]
            + pnl["opex"]
            + pnl["other_expense"]
            + pnl["tax"],
        }
    return {
        "run_id": run_id,
        "period": period,
        "closing": None
        if closing is None
        else {
            "run_id": closing["run_id"],
            "period": closing["period"],
            "finished_at": closing["finished_at"],
            "net_profit": closing["net_profit"],
            "invariants_passed": bool(closing["invariants_passed"]),
            "verdict_passed": None
            if closing["verdict_passed"] is None
            else bool(closing["verdict_passed"]),
            "status": closing_status(closing, pending),
            "report": closing["report"],
            "packet_path": closing["packet_path"],
        },
        "pnl": pnl,
        "invariants": (packet or {}).get("invariants") or [],
        "verdict": (packet or {}).get("verdict"),
        "report": (packet or {}).get("report") or (closing or {}).get("report"),
        "packet": None
        if packet is None
        else {
            "sha256": packet.get("sha256"),
            "sha256_ok": packet.get("sha256_ok"),
            "created_at": packet.get("created_at"),
            "artifacts": packet.get("artifacts") or [],
        },
        "transactions": transactions,
        "issues": issues,
        "review": {
            "items": [
                {
                    "id": item["id"],
                    "date": item["date"],
                    "account": item["account"],
                    "direction": item["direction"],
                    "amount": item["amount"],
                    "description": item["description"],
                    "notes": parse_notes(item["notes"]),
                    "suggestion": item["suggestion"],
                    "confidence": item["confidence"],
                    "reason": item["reason"],
                    "status": item["status"],
                    "answered_category": item["answered_category"],
                }
                for item in items
            ],
            "pending": pending,
        },
    }


def review_payload(store: IngestStore, run_id: str) -> dict | None:
    items = review_items_for_run(store, run_id)
    found = rows(store, "SELECT * FROM closings WHERE run_id = ?", (run_id,))
    if not items and not found:
        return None
    closing = found[0] if found else None
    return {
        "run_id": run_id,
        "period": closing["period"] if closing else items[0]["period"],
        "closing_status": closing_status(
            closing, sum(1 for i in items if i["status"] == "pending")
        ),
        "categories": [
            {
                "name": category.name,
                "group": category.group,
                "direction": category.direction,
                "threshold": category.threshold,
            }
            for category in CATEGORIES
        ],
        "items": [
            {
                "id": item["id"],
                "date": item["date"],
                "account": item["account"],
                "direction": item["direction"],
                "amount": item["amount"],
                "description": item["description"],
                "notes": parse_notes(item["notes"]),
                "suggestion": item["suggestion"],
                "confidence": item["confidence"],
                "reason": item["reason"],
                "status": item["status"],
                "answered_category": item["answered_category"],
            }
            for item in items
        ],
    }


TRUNCATED = "chars truncated"


def phoenix_trace_spans(settings: Settings, run_id: str) -> list[dict]:
    """Read a run's spans from Phoenix, degrading to [] when it is off.

    Args:
        settings: Engine settings carrying the Phoenix endpoint and auth.
        run_id: Engine run id.

    Returns:
        Phoenix spans, or an empty list when Phoenix is unavailable.
    """
    from app.observability.phoenix_read import cached_trace_spans

    try:
        return cached_trace_spans(settings, run_id)
    except Exception:
        return []


def merge_trace_spans(local: list[dict], remote: list[dict]) -> list[dict]:
    """Merge Phoenix spans into the local mirror, enriching prompt text.

    Args:
        local: Spans read from the engine store or the SQLite mirror.
        remote: Spans Phoenix holds for the same run.

    Returns:
        Local spans tagged source="mirror" (attributes filled from Phoenix
        when missing or truncated) plus Phoenix-only spans, sorted by start.
    """
    by_id = {span.get("span_id"): span for span in remote if span.get("span_id")}
    merged: list[dict] = []
    seen: set[str] = set()
    for span in local:
        span = {**span, "source": span.get("source") or "mirror"}
        other = by_id.get(span.get("span_id"))
        if other is not None:
            attrs = dict(span.get("attributes") or {})
            used_phoenix = False
            for key, value in (other.get("attributes") or {}).items():
                current = attrs.get(key)
                truncated = isinstance(current, str) and TRUNCATED in current
                if current in (None, "") or truncated:
                    attrs[key] = value
                    used_phoenix = True
            span["attributes"] = attrs
            if used_phoenix:
                span["source"] = "phoenix"
            seen.add(str(span.get("span_id")))
        merged.append(span)
    merged.extend(span for sid, span in by_id.items() if sid not in seen)
    merged.sort(key=lambda s: (s.get("started_at") or "", s.get("span_id") or ""))
    return merged


def trace_payload(store: IngestStore, run_id: str, settings: Settings) -> dict:
    spans = spans_for_best(store, settings, run_id)
    remote = phoenix_trace_spans(settings, run_id)
    if remote:
        spans = merge_trace_spans(spans, remote)
    else:
        spans = [{**span, "source": span.get("source") or "mirror"} for span in spans]
    sources = {"mirror": 0, "phoenix": 0, "read_from_phoenix": len(remote)}
    for span in spans:
        sources["phoenix" if span.get("source") == "phoenix" else "mirror"] += 1
    return {
        "run_id": run_id,
        "spans": spans,
        "totals": span_totals(spans, settings),
        "llm": [s for s in spans if s.get("kind") == "LLM"],
        "gates": [s for s in spans if s.get("kind") == "GUARDRAIL"],
        "sources": sources,
    }


def bank_line_detail(store: IngestStore, line_id: str) -> dict | None:
    found = rows(store, "SELECT * FROM bank_lines WHERE id = ?", (line_id,))
    if not found:
        return None
    line = found[0]
    documents = rows(store, "SELECT * FROM documents WHERE id = ?", (line["doc_id"],))
    summary = rows(
        store, "SELECT * FROM statement_summaries WHERE doc_id = ?", (line["doc_id"],)
    )
    entries = rows(
        store,
        """SELECT l.*, c.finished_at FROM ledger_entries l
                             JOIN closings c ON c.run_id = l.run_id
                             WHERE l.bank_line_id = ? ORDER BY c.finished_at DESC LIMIT 20""",
        (line_id,),
    )
    for entry in entries:
        entry["evidence_ids"] = json.loads(entry.get("evidence_ids") or "[]")
    return {
        "bank_line": line,
        "document": documents[0] if documents else None,
        "statement_summary": summary[0] if summary else None,
        "ledger_entries": entries,
    }


def evidence_detail(store: IngestStore, evidence_id: str) -> dict | None:
    found = rows(store, "SELECT * FROM evidences WHERE id = ?", (evidence_id,))
    if not found:
        return None
    evidence = found[0]
    documents = rows(
        store, "SELECT * FROM documents WHERE id = ?", (evidence["doc_id"],)
    )
    entries = rows(
        store,
        """SELECT l.*, c.finished_at FROM ledger_entries l
                             JOIN closings c ON c.run_id = l.run_id
                             WHERE l.evidence_ids LIKE ? ORDER BY c.finished_at DESC LIMIT 20""",
        (f'%"{evidence_id}"%',),
    )
    for entry in entries:
        entry["evidence_ids"] = json.loads(entry.get("evidence_ids") or "[]")
    return {
        "evidence": evidence,
        "document": documents[0] if documents else None,
        "ledger_entries": entries,
    }


def today_period() -> str:
    return date.today().strftime("%Y-%m")


def chat_run_usage(store: IngestStore, run_id: str, spans_path: str = "") -> dict:
    spans = spans_for_store(store, run_id) or (
        spans_for(spans_path, run_id) if spans_path else []
    )
    llm = [span for span in spans if span.get("kind") == "LLM"]
    tokens_in = sum(
        int(span["attributes"].get("llm.token_count.prompt") or 0) for span in llm
    )
    tokens_out = sum(
        int(span["attributes"].get("llm.token_count.completion") or 0) for span in llm
    )
    return {
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
        "tokens_total": tokens_in + tokens_out,
        "calls": len(llm),
    }


def quota_state(store: IngestStore, settings: Settings) -> dict:
    daily_limit = int(
        setting(store, "chat_daily_tokens", str(settings.chat_daily_tokens)) or 0
    )
    weekly_limit = int(
        setting(store, "chat_weekly_tokens", str(settings.chat_weekly_tokens)) or 0
    )
    today = date.today()
    week_start = today - timedelta(days=today.weekday())
    daily_used = rows(
        store,
        """SELECT COALESCE(SUM(tokens_in + tokens_out), 0) AS used FROM chat_messages
                                WHERE role = 'assistant' AND usage_day = ?""",
        (today.isoformat(),),
    )[0]["used"]
    weekly_used = rows(
        store,
        """SELECT COALESCE(SUM(tokens_in + tokens_out), 0) AS used FROM chat_messages
                                 WHERE role = 'assistant' AND usage_day >= ?""",
        (week_start.isoformat(),),
    )[0]["used"]
    return {
        "day": today.isoformat(),
        "week_start": week_start.isoformat(),
        "daily": {
            "limit": daily_limit,
            "used": int(daily_used),
            "remaining": None
            if daily_limit <= 0
            else max(0, daily_limit - int(daily_used)),
            "percent": 0
            if daily_limit <= 0
            else min(100, round(int(daily_used) / daily_limit * 100, 1)),
        },
        "weekly": {
            "limit": weekly_limit,
            "used": int(weekly_used),
            "remaining": None
            if weekly_limit <= 0
            else max(0, weekly_limit - int(weekly_used)),
            "percent": 0
            if weekly_limit <= 0
            else min(100, round(int(weekly_used) / weekly_limit * 100, 1)),
        },
    }


def quota_exceeded(quota: dict) -> str | None:
    daily, weekly = quota["daily"], quota["weekly"]
    if daily["limit"] > 0 and daily["used"] >= daily["limit"]:
        return f"Kuota token harian habis ({daily['used']:,} / {daily['limit']:,})."
    if weekly["limit"] > 0 and weekly["used"] >= weekly["limit"]:
        return f"Kuota token mingguan habis ({weekly['used']:,} / {weekly['limit']:,})."
    return None
