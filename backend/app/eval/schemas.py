"""Schemas for LLM/RAG evaluation metrics and reports."""

from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field

ScenarioCategory = Literal["hitung", "cari", "catat", "honest_refusal"]


class EvalScenario(BaseModel):
    """Single test scenario in the golden evaluation dataset."""

    id: str
    category: ScenarioCategory
    question: str
    period: str | None = None
    today: str | None = None
    expected_intent: str | None = None
    expected_query_id: str | None = None
    expected_refusal: bool = False
    expected_key_points: list[str] = Field(default_factory=list)
    expected_numbers: list[float] = Field(default_factory=list)
    forbidden_numbers: list[float] = Field(default_factory=list)
    notes: str | None = None


class MetricScore(BaseModel):
    """Normalized 0.0 - 1.0 metric score with diagnostic details."""

    score: float = Field(ge=0.0, le=1.0)
    details: dict[str, Any] = Field(default_factory=dict)


class ScenarioResult(BaseModel):
    """Result of running one evaluation scenario."""

    scenario_id: str
    category: ScenarioCategory
    question: str
    intent: str | None = None
    query_id: str | None = None
    answer: str
    intent_matched: bool
    retrieved_context_count: int
    faithfulness: MetricScore
    answer_relevancy: MetricScore
    hallucination: MetricScore
    completeness: MetricScore
    issues: list[dict[str, Any]] = Field(default_factory=list)
    duration_ms: float = 0.0


class CategoryMean(BaseModel):
    """Mean metrics for a scenario category or overall suite."""

    count: int = 0
    faithfulness: float = 0.0
    answer_relevancy: float = 0.0
    hallucination: float = 0.0
    completeness: float = 0.0
    intent_accuracy: float = 0.0


class EvalReport(BaseModel):
    """Aggregate evaluation report."""

    created_at: str
    mode: str
    model_info: dict[str, Any] = Field(default_factory=dict)
    total_scenarios: int
    overall_means: CategoryMean
    by_category: dict[str, CategoryMean] = Field(default_factory=dict)
    scenarios: list[ScenarioResult] = Field(default_factory=list)
