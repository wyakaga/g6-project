from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response

from .app import get_ctx
from .auth import COOKIE, issue_cookie, role, role_for_password
from .jobs import AppContext
from .schemas import LoginBody
from app.auth.users import authenticate

router = APIRouter(prefix="/auth", tags=["auth"])


def _cookie_params() -> dict:
    """Return cookie security options based on environment and settings."""
    from app.config import settings as g6_settings

    is_prod = g6_settings.environment.lower() in ("production", "prod", "staging")
    secure = (
        g6_settings.cookie_secure
        if g6_settings.cookie_secure is not None
        else is_prod
    )
    samesite = (
        g6_settings.cookie_samesite
        if g6_settings.cookie_samesite is not None
        else ("none" if is_prod else "lax")
    )
    return {
        "httponly": True,
        "secure": secure,
        "samesite": samesite,
        "path": "/",
    }


@router.post("/login")
def login(
    body: LoginBody, response: Response, ctx: AppContext = Depends(get_ctx)
) -> dict:
    if ctx.settings.auth_disabled:
        return {"role": "reviewer", "auth_disabled": True}
    cookie_opts = _cookie_params()
    if body.email:
        user = authenticate(ctx.store, body.email, body.password)
        if user is None:
            raise HTTPException(status_code=401, detail="email atau password salah")
        found = str(user["role"])
        response.set_cookie(
            COOKIE,
            issue_cookie(ctx.settings, found),
            httponly=cookie_opts["httponly"],
            secure=cookie_opts["secure"],
            samesite=cookie_opts["samesite"],
            max_age=ctx.settings.session_hours * 3600,
            path=cookie_opts["path"],
        )
        return {"role": found, "auth_disabled": False, "email": user["email"]}
    found = role_for_password(body.password, ctx.settings)
    if found is None:
        raise HTTPException(status_code=401, detail="password salah")
    response.set_cookie(
        COOKIE,
        issue_cookie(ctx.settings, found),
        httponly=cookie_opts["httponly"],
        secure=cookie_opts["secure"],
        samesite=cookie_opts["samesite"],
        max_age=ctx.settings.session_hours * 3600,
        path=cookie_opts["path"],
    )
    return {"role": found, "auth_disabled": False}


@router.post("/logout")
def logout(response: Response) -> dict:
    cookie_opts = _cookie_params()
    response.delete_cookie(
        COOKIE,
        path=cookie_opts["path"],
        secure=cookie_opts["secure"],
        samesite=cookie_opts["samesite"],
    )
    return {"ok": True}


@router.get("/me")
def me(role_name: str = Depends(role), ctx: AppContext = Depends(get_ctx)) -> dict:
    return {"role": role_name, "auth_disabled": ctx.settings.auth_disabled}
