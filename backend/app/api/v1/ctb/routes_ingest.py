from __future__ import annotations

import asyncio
import json
import re
import shutil
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import StreamingResponse

from app.domain import RawInput
from app.ingestion.runner import new_run_id

from .app import get_ctx
from .jobs import AppContext, start_ingest

router = APIRouter(tags=["ingest"])
PERIOD = re.compile(r"^\d{4}-\d{2}$")
UNSAFE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def safe_name(name: str) -> str:
    return UNSAFE.sub("_", Path(name).name)[:120] or "file"


@router.post("/ingest")
async def post_ingest(
    period: str = Form(...),
    ocr: bool = Form(True),
    files: list[UploadFile] = File(...),
    ctx: AppContext = Depends(get_ctx),
) -> dict:
    if not PERIOD.match(period):
        raise HTTPException(status_code=400, detail="period harus berbentuk YYYY-MM")
    if not files:
        raise HTTPException(status_code=400, detail="tidak ada file yang diunggah")
    active = ctx.jobs.active_for("ingest", "period", period)
    if active:
        raise HTTPException(
            status_code=409,
            detail=f"ingestion untuk {period} masih berjalan: {active['id']}",
        )
    run_id = new_run_id(period)
    folder = Path(ctx.settings.uploads_dir) / run_id
    folder.mkdir(parents=True, exist_ok=True)
    inputs: list[RawInput] = []
    for index, upload in enumerate(files):
        name = f"{index:03d}_{safe_name(upload.filename or 'berkas')}"
        path = folder / name
        with open(path, "wb") as handle:
            shutil.copyfileobj(upload.file, handle)
        inputs.append(RawInput(source="upload", path=str(path)))
    job = start_ingest(ctx, inputs, period, ocr, run_id)
    return {"job": job, "run_id": run_id}


@router.get("/jobs")
def get_jobs(ctx: AppContext = Depends(get_ctx)) -> dict:
    return {"jobs": ctx.jobs.list()}


@router.get("/jobs/{job_id}")
def get_job(job_id: str, ctx: AppContext = Depends(get_ctx)) -> dict:
    job = ctx.jobs.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job tidak ditemukan")
    return job


@router.get("/jobs/{job_id}/events")
async def job_events(
    job_id: str, ctx: AppContext = Depends(get_ctx)
) -> StreamingResponse:
    if ctx.jobs.get(job_id) is None:
        raise HTTPException(status_code=404, detail="job tidak ditemukan")

    async def stream():
        last = None
        while True:
            job = ctx.jobs.get(job_id)
            if job is None:
                yield "event: error\ndata: {}\n\n"
                break
            payload = json.dumps(job, ensure_ascii=False)
            if payload != last:
                yield f"data: {payload}\n\n"
                last = payload
            if job["status"] in ("done", "failed"):
                break
            await asyncio.sleep(0.5)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
