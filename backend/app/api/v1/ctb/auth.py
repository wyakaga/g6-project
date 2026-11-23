from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time

from fastapi import HTTPException, Request

from app.engine_settings import Settings

COOKIE = "ctb_session"


def encode(payload: dict, secret: bytes) -> str:
    body = base64.urlsafe_b64encode(
        json.dumps(payload, separators=(",", ":")).encode()
    ).rstrip(b"=")
    signature = hmac.new(secret, body, hashlib.sha256).digest()
    return (
        body.decode() + "." + base64.urlsafe_b64encode(signature).rstrip(b"=").decode()
    )


def decode(token: str, secret: bytes) -> dict | None:
    try:
        body, signature = token.split(".", 1)
        expected = hmac.new(secret, body.encode(), hashlib.sha256).digest()
        given = base64.urlsafe_b64decode(signature + "=" * (-len(signature) % 4))
        if not hmac.compare_digest(expected, given):
            return None
        payload = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload
    except (ValueError, TypeError, json.JSONDecodeError):
        return None


def role_for_password(password: str, settings: Settings) -> str | None:
    if settings.manager_password and hmac.compare_digest(
        password, settings.manager_password
    ):
        return "data_manager"
    if hmac.compare_digest(password, settings.ui_password):
        return "reviewer"
    return None


def issue_cookie(settings: Settings, role: str) -> str:
    return encode(
        {"role": role, "exp": int(time.time()) + settings.session_hours * 3600},
        secret(settings),
    )


def secret(settings: Settings) -> bytes:
    if settings.secret:
        return settings.secret.encode()
    path = os.path.join(os.path.dirname(settings.db_path) or ".", ".ui_secret")
    if os.path.exists(path):
        with open(path, "rb") as handle:
            return handle.read()
    value = base64.urlsafe_b64encode(os.urandom(32))
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(value)
    return value


def role(request: Request) -> str:
    ctx = request.app.state.ctx
    if ctx.settings.auth_disabled:
        return "reviewer"
    payload = decode(request.cookies.get(COOKIE, ""), ctx.secret)
    if payload is None or payload.get("role") not in (
        "reviewer",
        "data_manager",
        "data_steward",
    ):
        raise HTTPException(status_code=401, detail="belum masuk")
    return payload["role"]


def require_reviewer(role_name: str) -> None:
    if role_name != "reviewer":
        raise HTTPException(status_code=403, detail="butuh peran peninjau")
