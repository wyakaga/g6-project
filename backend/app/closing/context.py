from __future__ import annotations

from dataclasses import dataclass

from app.ingestion.store import IngestStore
from app.judgment.jev_client import Judge
from app.llm.client import LlmClient
from app.observability.tracing import Phoenix


@dataclass
class ClosingContext:
    px: Phoenix
    store: IngestStore
    llm: LlmClient | None = None
    packet_dir: str = "data/packets"
    auto_accept_review: bool = False
    judge: Judge | None = None
