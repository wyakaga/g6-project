from __future__ import annotations

from dataclasses import dataclass

from app.rag.embedder import Embedder
from app.llm.client import LlmClient
from app.observability.tracing import Phoenix

from .ocr import OcrEngine
from .store import IngestStore


@dataclass
class IngestContext:
    px: Phoenix
    ocr: OcrEngine | None = None
    store: IngestStore | None = None
    llm: LlmClient | None = None
    embedder: Embedder | None = None
    wiki_dir: str = ""
