from __future__ import annotations

import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from app.ledger.repository import ensure_schema, rows
from app.closing.runner import (
    answer_review,
    new_closing_id,
    pending_review,
    run_closing,
)
from app.ingestion.runner import new_run_id, run_ingestion
from app.ingestion.store import IngestStore
from app.observability.tracing import Phoenix

from .auth import secret as session_secret


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def summarize_update(update: dict) -> dict:
    summary = {}
    for key, value in (update or {}).items():
        if isinstance(value, (list, dict)):
            summary[key] = len(value)
        else:
            summary[key] = value
    return summary


JOB_PLANS = {
    "ingest": [
        "intake",
        "parse_mutation",
        "parse_cash_report",
        "read_receipt",
        "parse_policy",
        "embed_policy",
        "compile_wiki",
        "validate",
        "persist",
    ],
    "closing": [
        "load",
        "reconcile",
        "categorize",
        "review",
        "ledger",
        "report",
        "audit",
    ],
    "review": ["ledger", "report", "audit"],
}


class JobRegistry:
    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.jobs: dict[str, dict] = {}
        self.threads: dict[str, threading.Thread] = {}

    def create(self, kind: str, meta: dict) -> dict:
        plan = JOB_PLANS.get(kind, [])
        job = {
            "id": f"job_{uuid.uuid4().hex[:10]}",
            "kind": kind,
            "status": "queued",
            "created_at": now(),
            "updated_at": now(),
            "plan": plan,
            "progress": {"done": 0, "total": len(plan), "percent": 0},
            "nodes": [],
            "meta": meta,
            "result": None,
            "error": None,
        }
        with self.lock:
            self.jobs[job["id"]] = job
        return job

    def update(self, job_id: str, **changes) -> None:
        with self.lock:
            job = self.jobs.get(job_id)
            if job is None:
                return
            job.update(changes)
            if changes.get("status") in ("done", "failed"):
                total = job["progress"].get("total") or 0
                done = (
                    total
                    if changes["status"] == "done"
                    else job["progress"].get("done", 0)
                )
                job["progress"] = {
                    "done": done,
                    "total": total,
                    "percent": 100
                    if total == 0 or done >= total
                    else round(done / total * 100),
                }
            job["updated_at"] = now()

    def node(self, job_id: str, name: str, summary: dict) -> None:
        with self.lock:
            job = self.jobs.get(job_id)
            if job is None:
                return
            job["nodes"].append({"name": name, "at": now(), "summary": summary})
            plan = job.get("plan") or []
            done = len({node["name"] for node in job["nodes"]} & set(plan))
            total = len(plan)
            job["progress"] = {
                "done": done,
                "total": total,
                "percent": 100 if total == 0 else round(done / total * 100),
            }
            job["updated_at"] = now()

    def get(self, job_id: str) -> dict | None:
        with self.lock:
            job = self.jobs.get(job_id)
            return (
                None
                if job is None
                else {
                    **job,
                    "nodes": list(job["nodes"]),
                    "progress": dict(job["progress"]),
                    "plan": list(job["plan"]),
                }
            )

    def list(self) -> list[dict]:
        with self.lock:
            return sorted(
                (
                    {
                        **job,
                        "nodes": list(job["nodes"]),
                        "progress": dict(job["progress"]),
                        "plan": list(job["plan"]),
                    }
                    for job in self.jobs.values()
                ),
                key=lambda job: job["created_at"],
                reverse=True,
            )

    def start(self, job: dict, target) -> dict:
        thread = threading.Thread(target=target, name=job["id"], daemon=True)
        with self.lock:
            self.threads[job["id"]] = thread
        thread.start()
        return job

    def active_for(self, kind: str, key: str, value: str) -> dict | None:
        with self.lock:
            for job in self.jobs.values():
                if (
                    job["kind"] == kind
                    and job["status"] in ("queued", "running")
                    and job["meta"].get(key) == value
                ):
                    return {**job, "nodes": list(job["nodes"])}
        return None


class AppContext:
    def __init__(self, settings) -> None:
        self.settings = settings
        for p in (settings.checkpoints_path, settings.spans_path):
            try:
                Path(p).parent.mkdir(parents=True, exist_ok=True)
            except OSError:
                pass
        for p in (settings.packets_dir, settings.uploads_dir):
            try:
                Path(p).mkdir(parents=True, exist_ok=True)
            except OSError:
                pass
        self.store = IngestStore(settings.db_path)
        ensure_schema(self.store)
        self.secret = session_secret(settings)
        self.jobs = JobRegistry()
        self.checkpointer = None
        self._checkpointer_stack = None
        if self.store.dialect == "postgres":
            try:
                from contextlib import ExitStack

                from langgraph.checkpoint.postgres import PostgresSaver

                self._checkpointer_stack = ExitStack()
                self.checkpointer = self._checkpointer_stack.enter_context(
                    PostgresSaver.from_conn_string(settings.db_path)
                )
                self.checkpointer.setup()
            except Exception:
                self.checkpointer = None
                if self._checkpointer_stack is not None:
                    self._checkpointer_stack.close()
                    self._checkpointer_stack = None
        if self.checkpointer is None:
            try:
                from langgraph.checkpoint.sqlite import SqliteSaver
                import sqlite3

                self.checkpointer = SqliteSaver(
                    sqlite3.connect(settings.checkpoints_path, check_same_thread=False)
                )
            except Exception:
                self.checkpointer = None
        from app.engine_settings import phoenix_headers

        self.phoenix = Phoenix(
            endpoint=settings.phoenix_endpoint,
            headers=phoenix_headers(settings),
            batch=settings.phoenix_batch,
            spans_path=settings.spans_path,
            span_store=self.store,
        )
        self.lock = threading.Lock()
        self._llm = None
        self._llm_attempted = False
        self._embedder = None
        self._embedder_attempted = False
        self._judge = None
        self._judge_attempted = False

    def llm(self):
        with self.lock:
            if not self._llm_attempted:
                from app.llm.factory import build_llm

                self._llm = build_llm(self.store)
                self._llm_attempted = True
        return self._llm

    def embedder(self):
        with self.lock:
            if not self._embedder_attempted:
                from app.llm.factory import build_embedder

                try:
                    self._embedder = build_embedder()
                except Exception:
                    self._embedder = None
                self._embedder_attempted = True
        return self._embedder

    def judge(self):
        with self.lock:
            if not self._judge_attempted:
                from app.llm.factory import build_judge

                self._judge = build_judge(self.store)
                self._judge_attempted = True
        return self._judge

    def ocr(self):
        from app.llm.factory import build_ocr

        return build_ocr(self.store, self.llm(), self.phoenix)

    def reset_models(self) -> None:
        with self.lock:
            self._llm = self._judge = None
            self._llm_attempted = self._judge_attempted = False

    def close(self) -> None:
        try:
            self.phoenix.shutdown()
        except Exception:
            pass
        try:
            self.store.close()
        except Exception:
            pass
        if self._checkpointer_stack is not None:
            try:
                self._checkpointer_stack.close()
            except Exception:
                pass
        elif self.checkpointer is not None:
            try:
                self.checkpointer.conn.close()
            except Exception:
                pass


def ingest_result(store: IngestStore, state: dict) -> dict:
    documents = state.get("documents", [])
    types: dict[str, int] = {}
    for document in documents:
        types[document["doc_type"]] = types.get(document["doc_type"], 0) + 1
    issues: dict[str, int] = {}
    for issue in state.get("issues", []):
        issues[issue["code"]] = issues.get(issue["code"], 0) + 1
    run = rows(
        store, "SELECT n_new_documents FROM runs WHERE run_id = ?", (state["run_id"],)
    )
    return {
        "run_id": state["run_id"],
        "period": state["period"],
        "documents": len(documents),
        "documents_by_type": types,
        "new_documents": run[0]["n_new_documents"] if run else 0,
        "issues": len(state.get("issues", [])),
        "issues_by_code": issues,
        "bank_lines": len(state.get("bank_lines", [])),
        "book_entries": len(state.get("book_entries", [])),
        "evidences": len(state.get("evidences", [])),
        "policy_chunks": len(state.get("policy_chunks", [])),
    }


def start_ingest(
    ctx: AppContext,
    inputs: list,
    period: str,
    ocr_enabled: bool,
    run_id: str | None = None,
) -> dict:
    run_id = run_id or new_run_id(period)
    job = ctx.jobs.create(
        "ingest", {"period": period, "run_id": run_id, "files": len(inputs)}
    )

    def target() -> None:
        ctx.jobs.update(job["id"], status="running")
        try:
            ocr = ctx.ocr() if ocr_enabled else None
            state = run_ingestion(
                inputs,
                period,
                px=ctx.phoenix,
                ocr=ocr,
                store=ctx.store,
                llm=ctx.llm(),
                embedder=ctx.embedder(),
                wiki_dir=getattr(ctx.settings, "wiki_dir", ""),
                checkpointer=ctx.checkpointer,
                run_id=run_id,
                on_node=lambda name, update: ctx.jobs.node(
                    job["id"], name, summarize_update(update)
                ),
            )
            ctx.jobs.update(
                job["id"], status="done", result=ingest_result(ctx.store, state)
            )
        except Exception as error:
            ctx.jobs.update(
                job["id"], status="failed", error=f"{type(error).__name__}: {error}"
            )

    return ctx.jobs.start(job, target)


def closing_result(state: dict) -> dict:
    pending = pending_review(state)
    pnl = state.get("pnl") or {}
    return {
        "run_id": state["run_id"],
        "period": state["period"],
        "status": "paused" if pending else "complete",
        "pending": len(pending),
        "net_profit": pnl.get("net_profit"),
        "invariants": [
            {"name": item["name"], "passed": item["passed"], "detail": item["detail"]}
            for item in state.get("invariants", [])
        ],
        "verdict": state.get("verdict"),
        "issues": [
            {"code": item["code"], "message": item["message"]}
            for item in state.get("issues", [])
        ],
    }


def start_closing(ctx: AppContext, period: str, auto_accept: bool) -> dict:
    run_id = new_closing_id(period)
    job = ctx.jobs.create(
        "closing", {"period": period, "run_id": run_id, "auto_accept": auto_accept}
    )

    def target() -> None:
        ctx.jobs.update(job["id"], status="running")
        try:
            state = run_closing(
                period,
                px=ctx.phoenix,
                store=ctx.store,
                llm=ctx.llm(),
                checkpointer=ctx.checkpointer,
                run_id=run_id,
                packet_dir=ctx.settings.packets_dir,
                auto_accept_review=auto_accept,
                judge=ctx.judge(),
                on_node=lambda name, update: ctx.jobs.node(
                    job["id"], name, summarize_update(update)
                ),
            )
            ctx.jobs.update(job["id"], status="done", result=closing_result(state))
        except Exception as error:
            ctx.jobs.update(
                job["id"], status="failed", error=f"{type(error).__name__}: {error}"
            )

    return ctx.jobs.start(job, target)


def start_review(ctx: AppContext, run_id: str, answers: dict[str, str]) -> dict:
    if ctx.checkpointer is None:
        raise RuntimeError("checkpoint store is not available; cannot resume a closing")
    job = ctx.jobs.create("review", {"run_id": run_id, "answers": len(answers)})

    def target() -> None:
        ctx.jobs.update(job["id"], status="running")
        try:
            state = answer_review(
                run_id,
                answers,
                px=ctx.phoenix,
                store=ctx.store,
                checkpointer=ctx.checkpointer,
                llm=ctx.llm(),
                packet_dir=ctx.settings.packets_dir,
                judge=ctx.judge(),
                on_node=lambda name, update: ctx.jobs.node(
                    job["id"], name, summarize_update(update)
                ),
            )
            ctx.jobs.update(job["id"], status="done", result=closing_result(state))
        except Exception as error:
            ctx.jobs.update(
                job["id"], status="failed", error=f"{type(error).__name__}: {error}"
            )

    return ctx.jobs.start(job, target)
