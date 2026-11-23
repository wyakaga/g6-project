from __future__ import annotations

from fastapi import APIRouter, Depends

from app.ledger.repository import save_settings

from .app import get_ctx
from .auth import require_reviewer, role
from .jobs import AppContext
from .schemas import SettingsBody
from .services import quota_state

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("")
def get_settings(ctx: AppContext = Depends(get_ctx)) -> dict:
    return {
        "chat": quota_state(ctx.store, ctx.settings),
        "defaults": {
            "chat_daily_tokens": ctx.settings.chat_daily_tokens,
            "chat_weekly_tokens": ctx.settings.chat_weekly_tokens,
        },
    }


@router.put("")
def put_settings(body: SettingsBody, role_name: str = Depends(role),
                 ctx: AppContext = Depends(get_ctx)) -> dict:
    require_reviewer(role_name)
    values = {}
    if body.chat_daily_tokens is not None:
        values["chat_daily_tokens"] = str(body.chat_daily_tokens)
    if body.chat_weekly_tokens is not None:
        values["chat_weekly_tokens"] = str(body.chat_weekly_tokens)
    if values:
        save_settings(ctx.store, values)
    return {
        "chat": quota_state(ctx.store, ctx.settings),
        "defaults": {
            "chat_daily_tokens": ctx.settings.chat_daily_tokens,
            "chat_weekly_tokens": ctx.settings.chat_weekly_tokens,
        },
    }
