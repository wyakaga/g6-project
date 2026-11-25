from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response

from .app import get_ctx
from .auth import COOKIE, issue_cookie, role, role_for_password
from .jobs import AppContext
from .schemas import LoginBody
from app.auth.users import authenticate

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login")
def login(
    body: LoginBody, response: Response, ctx: AppContext = Depends(get_ctx)
) -> dict:
    if ctx.settings.auth_disabled:
        return {"role": "reviewer", "auth_disabled": True}
    if body.email:
        user = authenticate(ctx.store, body.email, body.password)
        if user is None:
            raise HTTPException(status_code=401, detail="email atau password salah")
        found = str(user["role"])
        response.set_cookie(
            COOKIE,
            issue_cookie(ctx.settings, found),
            httponly=True,
            samesite="lax",
            max_age=ctx.settings.session_hours * 3600,
            path="/",
        )
        return {"role": found, "auth_disabled": False, "email": user["email"]}
    found = role_for_password(body.password, ctx.settings)
    if found is None:
        raise HTTPException(status_code=401, detail="password salah")
    response.set_cookie(
        COOKIE,
        issue_cookie(ctx.settings, found),
        httponly=True,
        samesite="lax",
        max_age=ctx.settings.session_hours * 3600,
        path="/",
    )
    return {"role": found, "auth_disabled": False}


@router.post("/logout")
def logout(response: Response) -> dict:
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@router.get("/me")
def me(role_name: str = Depends(role), ctx: AppContext = Depends(get_ctx)) -> dict:
    return {"role": role_name, "auth_disabled": ctx.settings.auth_disabled}
