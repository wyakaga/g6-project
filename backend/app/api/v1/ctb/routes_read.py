from __future__ import annotations

import mimetypes
import re
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse

from app.ledger.categories import CATEGORIES

from .app import get_ctx
from .jobs import AppContext
from .services import (
    bank_line_detail,
    dashboard,
    document_detail,
    document_graph,
    document_list,
    eval_latest,
    evidence_detail,
    ledger_query,
    ledger_periods,
    periods,
    review_summary,
    run_detail,
    runs_list,
    span_totals,
    spans_for_store,
    today_period,
    trace_payload,
    trace_runs,
)

router = APIRouter(tags=["read"])
PERIOD = re.compile(r"^\d{4}-\d{2}$")


def check_period(period: str | None) -> str | None:
    if period is not None and not PERIOD.match(period):
        raise HTTPException(status_code=400, detail="period harus berbentuk YYYY-MM")
    return period


@router.get("/eval/latest")
def get_eval_latest(ctx: AppContext = Depends(get_ctx)) -> dict:
    return eval_latest(ctx.store, ctx.settings)


@router.get("/graph")
def get_graph(ctx: AppContext = Depends(get_ctx)) -> dict:
    return document_graph(ctx.store)


@router.get("/periods")
def get_periods(ctx: AppContext = Depends(get_ctx)) -> dict:
    return {
        "periods": periods(ctx.store),
        "ledger_periods": ledger_periods(ctx.store),
        "today": today_period(),
    }


@router.get("/categories")
def get_categories() -> dict:
    return {
        "categories": [
            {
                "name": c.name,
                "group": c.group,
                "direction": c.direction,
                "description": c.description,
                "threshold": c.threshold,
            }
            for c in CATEGORIES
        ]
    }


@router.get("/review/summary")
def get_review_summary(ctx: AppContext = Depends(get_ctx)) -> dict:
    return review_summary(ctx.store)


@router.get("/trace/runs")
def get_trace_runs(ctx: AppContext = Depends(get_ctx)) -> dict:
    return {"runs": trace_runs(ctx.store)}


@router.get("/dashboard")
def get_dashboard(
    period: str | None = None, ctx: AppContext = Depends(get_ctx)
) -> dict:
    return dashboard(ctx.store, ctx.settings, check_period(period))


@router.get("/documents")
def get_documents(
    doc_type: str | None = None,
    account: str | None = None,
    period: str | None = None,
    issues: bool | None = None,
    q: str | None = None,
    ctx: AppContext = Depends(get_ctx),
) -> dict:
    check_period(period)
    found = document_list(ctx.store, doc_type, account, period, issues, q)
    return {"documents": found, "count": len(found)}


@router.get("/documents/{doc_id}")
def get_document(doc_id: str, ctx: AppContext = Depends(get_ctx)) -> dict:
    detail = document_detail(ctx.store, doc_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="dokumen tidak ditemukan")
    return detail


@router.get("/documents/{doc_id}/file")
def get_document_file(
    doc_id: str, download: bool = False, ctx: AppContext = Depends(get_ctx)
) -> FileResponse:
    detail = document_detail(ctx.store, doc_id)
    if detail is None or not detail["document"].get("path"):
        raise HTTPException(status_code=404, detail="file dokumen tidak tercatat")
    path = Path(detail["document"]["path"])
    if not path.is_absolute():
        path = Path.cwd() / path
    if not path.exists() or not path.is_file():
        raise HTTPException(
            status_code=404, detail=f"file tidak ada di disk: {path.name}"
        )
    media_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    return FileResponse(
        path,
        media_type=media_type,
        content_disposition_type="attachment" if download else "inline",
    )


@router.get("/runs")
def get_runs(period: str | None = None, ctx: AppContext = Depends(get_ctx)) -> dict:
    check_period(period)
    return {"runs": runs_list(ctx.store, period)}


@router.get("/runs/{run_id}")
def get_run(run_id: str, ctx: AppContext = Depends(get_ctx)) -> dict:
    detail = run_detail(ctx.store, run_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="run tidak ditemukan")
    return detail


@router.get("/runs/{run_id}/trace")
def get_trace(run_id: str, ctx: AppContext = Depends(get_ctx)) -> dict:
    return trace_payload(ctx.store, run_id, ctx.settings)


@router.get("/ledger")
def get_ledger(
    run_id: str | None = None,
    period: str | None = None,
    account: str | None = None,
    category: str | None = None,
    direction: str | None = None,
    source: str | None = None,
    group: str | None = None,
    q: str | None = None,
    min_confidence: float | None = Query(None, ge=0, le=1),
    max_confidence: float | None = Query(None, ge=0, le=1),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    ctx: AppContext = Depends(get_ctx),
) -> dict:
    check_period(period)
    if direction not in (None, "in", "out"):
        raise HTTPException(status_code=400, detail="direction harus in atau out")
    return ledger_query(
        ctx.store,
        run_id=run_id,
        period=period,
        account=account,
        category=category,
        direction=direction,
        source=source,
        group=group,
        query=q,
        min_confidence=min_confidence,
        max_confidence=max_confidence,
        limit=limit,
        offset=offset,
    )


@router.get("/bank-lines/{line_id}")
def get_bank_line(line_id: str, ctx: AppContext = Depends(get_ctx)) -> dict:
    detail = bank_line_detail(ctx.store, line_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="baris bank tidak ditemukan")
    return detail


@router.get("/evidences/{evidence_id}")
def get_evidence(evidence_id: str, ctx: AppContext = Depends(get_ctx)) -> dict:
    detail = evidence_detail(ctx.store, evidence_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="bukti tidak ditemukan")
    return detail


@router.get("/stats/spans")
def get_span_stats(run_id: str, ctx: AppContext = Depends(get_ctx)) -> dict:
    return {
        "run_id": run_id,
        "totals": span_totals(spans_for_store(ctx.store, run_id), ctx.settings),
    }
