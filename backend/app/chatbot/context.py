from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from app.rag.embedder import Embedder
from app.ingestion.store import IngestStore
from app.judgment.jev_client import Judge
from app.llm.client import LlmClient
from app.observability.tracing import Phoenix


@dataclass
class ChatContext:
    px: Phoenix
    store: IngestStore
    llm: LlmClient | None = None
    embedder: Embedder | None = None
    today: date = field(default_factory=date.today)
    require_confirmation: bool = False
    judge: Judge | None = None
