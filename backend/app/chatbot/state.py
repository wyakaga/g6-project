from __future__ import annotations

import operator
from typing import Annotated, Literal, NotRequired, TypedDict

from app.domain import Issue

Intent = Literal["hitung", "cari", "catat", "lainnya"]


class Citation(TypedDict):
    n: int
    doc_id: str
    title: str
    section: str | None
    score: float
    excerpt: NotRequired[str]


class RetrievedContext(TypedDict):
    source_type: str
    label: str
    content: str
    metadata: NotRequired[dict]


class ChatState(TypedDict):
    message: str
    period: NotRequired[str | None]
    fallback_period: NotRequired[str | None]
    history: NotRequired[list[dict]]
    intent: NotRequired[Intent]
    query_id: NotRequired[str | None]
    params: NotRequired[dict]
    facts: NotRequired[dict]
    citations: NotRequired[list[Citation]]
    retrieved_context: NotRequired[list[RetrievedContext]]
    entry: NotRequired[dict]
    answer: NotRequired[str]
    issues: NotRequired[Annotated[list[Issue], operator.add]]
