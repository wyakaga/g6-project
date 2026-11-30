from __future__ import annotations

import uuid
from datetime import date

from app.rag.embedder import Embedder
from app.ingestion.store import IngestStore
from app.judgment.jev_client import Judge
from app.llm.client import LlmClient
from app.observability.tracing import Phoenix

from .context import ChatContext
from .graph import build_graph
from .state import ChatState


def ask(
    message: str,
    *,
    px: Phoenix,
    store: IngestStore,
    llm: LlmClient | None = None,
    embedder: Embedder | None = None,
    period: str | None = None,
    fallback_period: str | None = None,
    history: list[dict] | None = None,
    today: date | None = None,
    require_confirmation: bool = False,
    run_id: str | None = None,
    judge: Judge | None = None,
) -> ChatState:
    run_id = run_id or f"chat_{uuid.uuid4().hex[:8]}"
    context = ChatContext(
        px=px,
        store=store,
        llm=llm,
        embedder=embedder,
        today=today or date.today(),
        require_confirmation=require_confirmation,
        judge=judge,
    )
    payload: ChatState = {"message": message, "period": period}
    if fallback_period is not None:
        payload["fallback_period"] = fallback_period
    if history:
        payload["history"] = history
    with px.run(run_id, name="chat", flow="chat"):
        return build_graph().invoke(payload, context=context)
