from __future__ import annotations

import json
import threading
import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException

from app.ledger.categories import BY_NAME
from app.chatbot.runner import ask
from app.ledger.repository import (
    add_chat_message,
    chat_session_list,
    chat_session_messages,
    create_chat_session,
    delete_chat_session,
    get_chat_session,
    rename_chat_session,
    rows,
)

from .app import get_ctx
from .jobs import AppContext
from .schemas import ChatBody, EntryActionBody, SessionBody
from .services import chat_run_usage, quota_exceeded, quota_state

router = APIRouter(prefix="/chat", tags=["chat"])
_ACTIVE_LOCK = threading.Lock()
_ACTIVE_SESSIONS: set[str] = set()


def _session_context(store, session_id: str) -> tuple[list[dict], str | None]:
    messages = chat_session_messages(store, session_id)
    history = [
        {"role": m["role"], "content": m["content"]}
        for m in messages[-6:]
        if m.get("content")
    ]
    fallback_period: str | None = None
    for m in reversed(messages):
        if m.get("role") != "assistant" or not m.get("payload"):
            continue
        try:
            data = json.loads(m["payload"])
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and data.get("period"):
            fallback_period = str(data["period"])
            break
    return history, fallback_period


def message_payload(store, message: dict) -> dict:
    parsed = dict(message)
    try:
        parsed["payload"] = (
            json.loads(message["payload"]) if message.get("payload") else None
        )
    except json.JSONDecodeError:
        parsed["payload"] = None
    entry = (parsed["payload"] or {}).get("entry")
    if entry and entry.get("id"):
        found = rows(
            store,
            "SELECT status, category FROM chat_entries WHERE id = ?",
            (entry["id"],),
        )
        if found:
            parsed["payload"]["entry"] = entry | {
                "status": found[0]["status"],
                "category": found[0]["category"],
            }
    return parsed


@router.post("")
def post_chat(body: ChatBody, ctx: AppContext = Depends(get_ctx)) -> dict:
    session = get_chat_session(ctx.store, body.session_id) if body.session_id else None
    if body.session_id and session is None:
        raise HTTPException(status_code=404, detail="sesi chat tidak ditemukan")
    quota = quota_state(ctx.store, ctx.settings)
    blocked = quota_exceeded(quota)
    if blocked:
        raise HTTPException(status_code=429, detail=blocked)
    if session is None:
        session = create_chat_session(
            ctx.store, body.message.strip()[:60] or "Chat baru"
        )
    elif session["title"] == "Chat baru":
        rename_chat_session(
            ctx.store, session["id"], body.message.strip()[:60] or "Chat baru"
        )

    today = date.today().isoformat()
    sid = session["id"]
    with _ACTIVE_LOCK:
        if sid in _ACTIVE_SESSIONS:
            raise HTTPException(
                status_code=409,
                detail="permintaan chat untuk sesi ini masih diproses",
            )
        _ACTIVE_SESSIONS.add(sid)

    try:
        history, fallback_period = _session_context(ctx.store, sid)
        add_chat_message(ctx.store, sid, "user", body.message, usage_day=today)
        run_id = f"chat_{uuid.uuid4().hex[:8]}"
        state = ask(
            body.message,
            px=ctx.phoenix,
            store=ctx.store,
            llm=ctx.llm(),
            embedder=ctx.embedder(),
            period=body.period,
            fallback_period=fallback_period,
            history=history,
            require_confirmation=True,
            run_id=run_id,
            judge=ctx.judge(),
        )
        usage = chat_run_usage(ctx.store, run_id, ctx.settings.spans_path)
        payload = {
            "message": body.message,
            "intent": state.get("intent"),
            "answer": state.get("answer"),
            "facts": state.get("facts"),
            "citations": state.get("citations") or [],
            "retrieved_context": state.get("retrieved_context") or [],
            "entry": state.get("entry"),
            "issues": state.get("issues") or [],
            "period": state.get("period"),
            "session_id": sid,
            "usage": usage,
        }
        add_chat_message(
            ctx.store,
            sid,
            "assistant",
            payload["answer"] or "",
            intent=payload["intent"],
            payload=payload,
            tokens_in=usage["tokens_in"],
            tokens_out=usage["tokens_out"],
            usage_day=today,
        )
        return payload | {"quota": quota_state(ctx.store, ctx.settings)}
    finally:
        with _ACTIVE_LOCK:
            _ACTIVE_SESSIONS.discard(sid)


@router.get("/sessions")
def list_sessions(ctx: AppContext = Depends(get_ctx)) -> dict:
    return {"sessions": chat_session_list(ctx.store)}


@router.post("/sessions")
def new_session(body: SessionBody, ctx: AppContext = Depends(get_ctx)) -> dict:
    return {"session": create_chat_session(ctx.store, body.title or "Chat baru")}


@router.get("/sessions/{session_id}")
def session_detail(session_id: str, ctx: AppContext = Depends(get_ctx)) -> dict:
    session = get_chat_session(ctx.store, session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="sesi chat tidak ditemukan")
    return {
        "session": session,
        "messages": [
            message_payload(ctx.store, m)
            for m in chat_session_messages(ctx.store, session_id)
        ],
    }


@router.patch("/sessions/{session_id}")
def update_session(
    session_id: str, body: SessionBody, ctx: AppContext = Depends(get_ctx)
) -> dict:
    if get_chat_session(ctx.store, session_id) is None:
        raise HTTPException(status_code=404, detail="sesi chat tidak ditemukan")
    rename_chat_session(ctx.store, session_id, body.title or "Chat baru")
    return {"session": get_chat_session(ctx.store, session_id)}


@router.delete("/sessions/{session_id}")
def remove_session(session_id: str, ctx: AppContext = Depends(get_ctx)) -> dict:
    if get_chat_session(ctx.store, session_id) is None:
        raise HTTPException(status_code=404, detail="sesi chat tidak ditemukan")
    delete_chat_session(ctx.store, session_id)
    return {"ok": True}


@router.get("/quota")
def get_quota(ctx: AppContext = Depends(get_ctx)) -> dict:
    return quota_state(ctx.store, ctx.settings)


@router.get("/entries")
def list_entries(
    period: str | None = None,
    status: str | None = None,
    ctx: AppContext = Depends(get_ctx),
) -> dict:
    sql = "SELECT * FROM chat_entries WHERE 1 = 1"
    args: list = []
    if period:
        sql += " AND date LIKE ?"
        args.append(f"{period}%")
    if status == "open":
        sql += " AND status IN ('draft', 'possible_duplicate', 'pending')"
    elif status:
        sql += " AND status = ?"
        args.append(status)
    sql += " ORDER BY created_at DESC LIMIT 100"
    return {"entries": rows(ctx.store, sql, tuple(args))}


@router.post("/entries/{entry_id}/confirm")
def confirm_entry(
    entry_id: str,
    body: EntryActionBody | None = None,
    ctx: AppContext = Depends(get_ctx),
) -> dict:
    found = rows(ctx.store, "SELECT * FROM chat_entries WHERE id = ?", (entry_id,))
    if not found:
        raise HTTPException(status_code=404, detail="entri chat tidak ditemukan")
    sql = "UPDATE chat_entries SET status = 'confirmed'"
    args: list = []
    if body is not None and body.category:
        if body.category not in BY_NAME:
            raise HTTPException(
                status_code=400, detail=f"kategori tidak dikenal: {body.category}"
            )
        sql += ", category = ?"
        args.append(body.category)
    sql += " WHERE id = ?"
    args.append(entry_id)
    with ctx.store.lock, ctx.store.connection:
        ctx.store.connection.execute(sql, tuple(args))
    return {
        "entry": rows(
            ctx.store, "SELECT * FROM chat_entries WHERE id = ?", (entry_id,)
        )[0]
    }


@router.post("/entries/{entry_id}/reject")
def reject_entry(entry_id: str, ctx: AppContext = Depends(get_ctx)) -> dict:
    found = rows(ctx.store, "SELECT * FROM chat_entries WHERE id = ?", (entry_id,))
    if not found:
        raise HTTPException(status_code=404, detail="entri chat tidak ditemukan")
    with ctx.store.lock, ctx.store.connection:
        ctx.store.connection.execute(
            "UPDATE chat_entries SET status = 'rejected' WHERE id = ?", (entry_id,)
        )
    return {
        "entry": rows(
            ctx.store, "SELECT * FROM chat_entries WHERE id = ?", (entry_id,)
        )[0]
    }
