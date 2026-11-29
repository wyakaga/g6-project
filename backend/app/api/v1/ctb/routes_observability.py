from __future__ import annotations

from fastapi import APIRouter, Depends

from .app import get_ctx
from .jobs import AppContext
from .services import observability_summary

router = APIRouter(prefix="/observability", tags=["observability"])


@router.get("/summary")
def get_observability_summary(ctx: AppContext = Depends(get_ctx)) -> dict:
    return observability_summary(ctx.store, ctx.settings)
