from __future__ import annotations

from dataclasses import replace

from fastapi import APIRouter, Depends, HTTPException

from app import model_settings
from app.ledger.repository import save_settings

from .app import get_ctx
from .auth import require_reviewer, role
from .jobs import AppContext
from .schemas import ModelBody, OcrBody, SettingsBody
from .services import quota_state

router = APIRouter(prefix="/settings", tags=["settings"])


def models_payload(ctx: AppContext) -> dict:
    return {
        "roles": {
            name: model_settings.public_view(ctx.store, name)
            for name in model_settings.ROLES
        },
        "ocr": {
            "engine": model_settings.ocr_engine(ctx.store),
            "options": list(model_settings.OCR_ENGINES),
        },
    }


def known_role(name: str) -> str:
    if name not in model_settings.ROLES:
        raise HTTPException(status_code=404, detail="peran model tidak dikenal")
    return name


@router.get("/models")
def get_models(ctx: AppContext = Depends(get_ctx)) -> dict:
    return models_payload(ctx)


@router.put("/models/{name}")
def put_model(
    name: str,
    body: ModelBody,
    role_name: str = Depends(role),
    ctx: AppContext = Depends(get_ctx),
) -> dict:
    require_reviewer(role_name)
    model_settings.update(
        ctx.store,
        known_role(name),
        model=body.model,
        base_url=body.base_url,
        api_key=body.api_key,
        clear_api_key=body.clear_api_key,
        enabled=body.enabled,
    )
    ctx.reset_models()
    return models_payload(ctx)


@router.post("/models/{name}/test")
def test_model(
    name: str,
    body: ModelBody | None = None,
    role_name: str = Depends(role),
    ctx: AppContext = Depends(get_ctx),
) -> dict:
    require_reviewer(role_name)
    config = model_settings.resolve(ctx.store, known_role(name))
    if body is not None:
        config = replace(
            config,
            model=(body.model or "").strip() or config.model,
            base_url=(body.base_url or "").strip() or config.base_url,
            api_key=(body.api_key or "").strip() or config.api_key,
        )
    return model_settings.test_connection(config)


@router.get("/models/{name}/options")
def model_options(name: str, ctx: AppContext = Depends(get_ctx)) -> dict:
    return {
        "models": model_settings.list_models(
            model_settings.resolve(ctx.store, known_role(name))
        )
    }


@router.put("/ocr")
def put_ocr(
    body: OcrBody, role_name: str = Depends(role), ctx: AppContext = Depends(get_ctx)
) -> dict:
    require_reviewer(role_name)
    model_settings.set_ocr_engine(ctx.store, body.engine)
    return models_payload(ctx)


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
def put_settings(
    body: SettingsBody,
    role_name: str = Depends(role),
    ctx: AppContext = Depends(get_ctx),
) -> dict:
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
