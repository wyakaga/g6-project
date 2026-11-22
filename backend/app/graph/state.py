"""Shared graph state definition."""

from typing import Any

from pydantic import BaseModel, Field


class GraphState(BaseModel):
    """Pydantic state container passed between graph nodes."""

    run_id: str
    file_path: str | None = None
    account: str | None = None
    period: str | None = None
    raw_rows: list[dict[str, Any]] = Field(default_factory=list)
    normalized_rows: list[dict[str, Any]] = Field(default_factory=list)
    judgments: list[dict[str, Any]] = Field(default_factory=list)
    pic_queue: list[dict[str, Any]] = Field(default_factory=list)
    reconciliation_results: dict[str, Any] = Field(default_factory=dict)
    errors: list[str] = Field(default_factory=list)
    retry_count: int = 0
