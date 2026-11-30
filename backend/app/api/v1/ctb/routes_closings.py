from __future__ import annotations

import mimetypes
import re
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse

from app.ledger.categories import BY_NAME

from .app import get_ctx
from .auth import require_reviewer, role
from .jobs import AppContext, start_closing, start_review
from .schemas import ClosingBody, ReviewBody
from .services import closing_detail, closings_list, review_payload

router = APIRouter(prefix="/closings", tags=["closings"])
PERIOD = re.compile(r"^\d{4}-\d{2}$")


def can_resume(ctx: AppContext, run_id: str) -> bool:
    if ctx.checkpointer is None:
        return False
    try:
        return (
            ctx.checkpointer.get_tuple({"configurable": {"thread_id": run_id}})
            is not None
        )
    except Exception:
        return False


@router.get("")
def list_closings(ctx: AppContext = Depends(get_ctx)) -> dict:
    return {"closings": closings_list(ctx.store)}


@router.post("")
def create_closing(
    body: ClosingBody,
    role_name: str = Depends(role),
    ctx: AppContext = Depends(get_ctx),
) -> dict:
    if body.auto_accept:
        require_reviewer(role_name)
    if not PERIOD.match(body.period):
        raise HTTPException(status_code=400, detail="period harus berbentuk YYYY-MM")
    active = ctx.jobs.active_for("closing", "period", body.period)
    if active:
        raise HTTPException(
            status_code=409,
            detail=f"closing untuk {body.period} masih berjalan: {active['id']}",
        )
    job = start_closing(ctx, body.period, body.auto_accept)
    return {"job": job}


@router.get("/{run_id}")
def get_closing(run_id: str, ctx: AppContext = Depends(get_ctx)) -> dict:
    detail = closing_detail(ctx.store, run_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="closing tidak ditemukan")
    detail["can_resume"] = can_resume(ctx, run_id)
    return detail


@router.get("/{run_id}/review")
def get_review(run_id: str, ctx: AppContext = Depends(get_ctx)) -> dict:
    payload = review_payload(ctx.store, run_id)
    if payload is None:
        raise HTTPException(status_code=404, detail="antrean tinjauan tidak ditemukan")
    payload["can_resume"] = can_resume(ctx, run_id)
    return payload


@router.post("/{run_id}/review")
def post_review(
    run_id: str,
    body: ReviewBody,
    role_name: str = Depends(role),
    ctx: AppContext = Depends(get_ctx),
) -> dict:
    require_reviewer(role_name)
    payload = review_payload(ctx.store, run_id)
    if payload is None:
        raise HTTPException(status_code=404, detail="antrean tinjauan tidak ditemukan")
    pending = [item for item in payload["items"] if item["status"] == "pending"]
    if not pending:
        raise HTTPException(
            status_code=409, detail="tidak ada item yang menunggu tinjauan"
        )
    invalid = [
        category for category in body.answers.values() if category not in BY_NAME
    ]
    if invalid:
        raise HTTPException(
            status_code=400, detail=f"kategori tidak dikenal: {invalid[0]}"
        )
    if not can_resume(ctx, run_id):
        raise HTTPException(
            status_code=409,
            detail="checkpoint untuk run ini tidak ada di server ini; jalankan closing baru",
        )
    job = start_review(ctx, run_id, body.answers)
    return {"job": job}


@router.get("/{run_id}/packet")
def get_packet(run_id: str, ctx: AppContext = Depends(get_ctx)) -> dict:
    detail = closing_detail(ctx.store, run_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="closing tidak ditemukan")
    return {"run_id": run_id, "period": detail["period"], "packet": detail["packet"]}


@router.get("/{run_id}/packet/{filename}")
def download_packet_file(
    run_id: str, filename: str, ctx: AppContext = Depends(get_ctx)
) -> FileResponse:
    detail = closing_detail(ctx.store, run_id)
    if (
        detail is None
        or detail["closing"] is None
        or not detail["closing"].get("packet_path")
    ):
        raise HTTPException(status_code=404, detail="packet tidak tersedia")
    if "/" in filename or "\\" in filename or filename in (".", ".."):
        raise HTTPException(status_code=400, detail="nama file tidak valid")
    folder = Path(detail["closing"]["packet_path"])
    if folder.is_file():
        folder = folder.parent
    path = folder / filename
    if not path.exists() or not path.is_file():
        raise HTTPException(status_code=404, detail="file packet tidak ditemukan")
    return FileResponse(
        path,
        filename=filename,
        media_type=mimetypes.guess_type(filename)[0] or "application/octet-stream",
    )
