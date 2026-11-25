"""Runner and aggregator for the 4-metric evaluation suite."""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.chatbot.runner import ask
from app.ingestion.store import IngestStore
from app.judgment.jev_client import Judge
from app.llm.client import LlmClient
from app.observability.tracing import Phoenix
from app.rag.embedder import Embedder

from .evaluators import (
    evaluate_answer_relevancy,
    evaluate_completeness,
    evaluate_faithfulness,
    evaluate_hallucination,
    evaluate_numbers,
    extract_claims,
    serialize_retrieved_context,
    verify_claims_offline,
    verify_claims_with_judge,
    verify_claims_with_llm,
)
from .fixtures import build_eval_store
from .schemas import CategoryMean, EvalReport, EvalScenario, ScenarioResult

DEFAULT_DATASET_PATH = Path(__file__).parent / "golden_dataset.json"


def load_dataset(path: Path | str | None = None) -> list[EvalScenario]:
    """Load evaluation scenarios from JSON file."""
    p = Path(path) if path else DEFAULT_DATASET_PATH
    raw = json.loads(p.read_text(encoding="utf-8"))
    return [EvalScenario(**item) for item in raw]


def run_single_scenario(
    scenario: EvalScenario,
    store: IngestStore,
    px: Phoenix,
    llm: LlmClient | None,
    judge: Judge | None,
    embedder: Embedder | None,
) -> ScenarioResult:
    """Execute chatbot on one scenario and compute the 4 metrics."""
    t0 = time.perf_counter()
    state = ask(
        scenario.question,
        px=px,
        store=store,
        llm=llm,
        embedder=embedder,
        period=scenario.period,
        today=datetime.fromisoformat(scenario.today).date() if scenario.today else None,
        judge=judge,
    )
    duration_ms = round((time.perf_counter() - t0) * 1000, 2)

    answer = state.get("answer") or ""
    retrieved = state.get("retrieved_context") or []
    intent = state.get("intent")
    query_id = state.get("query_id")

    intent_matched = True
    if scenario.expected_intent:
        intent_matched = intent == scenario.expected_intent
        if scenario.expected_query_id:
            intent_matched = intent_matched and (query_id == scenario.expected_query_id)

    # 1. Number extraction & deterministic check
    all_numbers, unsupported_numbers = evaluate_numbers(
        answer, state, scenario.question, scenario
    )

    # 2. Extract & verify claims
    claims = extract_claims(answer, scenario.question, llm)
    context_str = serialize_retrieved_context(retrieved)

    if judge is not None:
        claims_verified = verify_claims_with_judge(claims, context_str, judge)
    elif llm is not None:
        claims_verified = verify_claims_with_llm(claims, context_str, llm)
    else:
        claims_verified = verify_claims_offline(
            claims, context_str, scenario.expected_refusal
        )

    # 3. Compute 4 metrics
    faithfulness = evaluate_faithfulness(claims_verified)
    hallucination = evaluate_hallucination(
        claims_verified, all_numbers, unsupported_numbers
    )
    relevancy = evaluate_answer_relevancy(
        scenario.question, answer, scenario, state, llm
    )
    completeness = evaluate_completeness(answer, scenario, llm)

    return ScenarioResult(
        scenario_id=scenario.id,
        category=scenario.category,
        question=scenario.question,
        intent=intent,
        query_id=query_id,
        answer=answer,
        intent_matched=intent_matched,
        retrieved_context_count=len(retrieved),
        faithfulness=faithfulness,
        answer_relevancy=relevancy,
        hallucination=hallucination,
        completeness=completeness,
        issues=[
            {"code": i["code"], "message": i["message"]}
            for i in state.get("issues", [])
        ],
        duration_ms=duration_ms,
    )


def compute_means(results: list[ScenarioResult]) -> CategoryMean:
    """Calculate mean scores for a group of scenario results."""
    if not results:
        return CategoryMean()
    n = len(results)
    return CategoryMean(
        count=n,
        faithfulness=round(sum(r.faithfulness.score for r in results) / n, 4),
        answer_relevancy=round(sum(r.answer_relevancy.score for r in results) / n, 4),
        hallucination=round(sum(r.hallucination.score for r in results) / n, 4),
        completeness=round(sum(r.completeness.score for r in results) / n, 4),
        intent_accuracy=round(
            sum(1.0 if r.intent_matched else 0.0 for r in results) / n, 4
        ),
    )


def evaluate_suite(
    scenarios: list[EvalScenario] | None = None,
    store: IngestStore | None = None,
    llm: LlmClient | None = None,
    judge: Judge | None = None,
    embedder: Embedder | None = None,
    mode: str = "live",
    seed_wiki: bool = True,
) -> EvalReport:
    """Run full evaluation suite across scenarios and compile aggregate report."""
    dataset = scenarios or load_dataset()
    px = Phoenix(endpoint="")  # Local tracer only; never export eval data externally

    own_store = False
    if store is None:
        store = build_eval_store(embedder=embedder, seed_wiki=seed_wiki)
        own_store = True

    try:
        results: list[ScenarioResult] = []
        for s in dataset:
            result = run_single_scenario(s, store, px, llm, judge, embedder)
            results.append(result)

        # Aggregate metrics
        overall = compute_means(results)
        by_cat: dict[str, list[ScenarioResult]] = {}
        for r in results:
            by_cat.setdefault(r.category, []).append(r)

        by_category = {cat: compute_means(items) for cat, items in by_cat.items()}

        model_info = {
            "llm": getattr(llm, "model", None) if llm else "disabled (offline)",
            "judge": getattr(judge, "model", None) if judge else "disabled (offline)",
            "embedder": getattr(embedder, "name", None) if embedder else "disabled",
        }

        return EvalReport(
            created_at=datetime.now(timezone.utc).isoformat(),
            mode=mode,
            model_info=model_info,
            total_scenarios=len(results),
            overall_means=overall,
            by_category=by_category,
            scenarios=results,
        )
    finally:
        if own_store:
            store.close()
        px.shutdown()


def render_markdown_report(report: EvalReport) -> str:
    """Render a human-readable Markdown baseline evaluation report."""
    lines = [
        "# Evaluasi LLM/RAG Baseline — Tanya Data",
        "",
        f"- **Tanggal Run**: `{report.created_at}`",
        f"- **Mode**: `{report.mode}`",
        f"- **Model**: LLM=`{report.model_info.get('llm')}`, Judge=`{report.model_info.get('judge')}`, Embedder=`{report.model_info.get('embedder')}`",
        f"- **Total Skenario**: `{report.total_scenarios}`",
        "",
        "## Ringkasan Metrik Keseluruhan",
        "",
        "| Metrik | Skor Rata-rata | Skala / Keterangan |",
        "|---|---|---|",
        f"| **Faithfulness** | **{report.overall_means.faithfulness:.4f}** | 0.0 - 1.0 (makin tinggi makin baik) |",
        f"| **Answer Relevancy** | **{report.overall_means.answer_relevancy:.4f}** | 0.0 - 1.0 (makin tinggi makin baik) |",
        f"| **Hallucination** | **{report.overall_means.hallucination:.4f}** | 0.0 - 1.0 (**0.0 = bersih**, 1.0 = parah) |",
        f"| **Completeness** | **{report.overall_means.completeness:.4f}** | 0.0 - 1.0 (makin tinggi makin baik) |",
        f"| **Akurasi Niat (Intent)** | **{report.overall_means.intent_accuracy * 100:.1f}%** | Persentase routing niat sesuai ekspektasi |",
        "",
        "## Rincian Per Kategori",
        "",
        "| Kategori | Jumlah | Faithfulness | Relevancy | Hallucination | Completeness | Intent Acc |",
        "|---|---|---|---|---|---|---|",
    ]

    for cat, m in report.by_category.items():
        lines.append(
            f"| `{cat}` | {m.count} | {m.faithfulness:.4f} | {m.answer_relevancy:.4f} | "
            f"{m.hallucination:.4f} | {m.completeness:.4f} | {m.intent_accuracy * 100:.1f}% |"
        )

    lines.extend(
        [
            "",
            "## Rincian Hasil Per Skenario",
            "",
            "| ID | Kat | Faith | Relev | Halluc | Compl | Intent OK | Jawaban Singkat |",
            "|---|---|---|---|---|---|---|---|",
        ]
    )

    for s in report.scenarios:
        ans_short = s.answer.replace("\n", " ")[:60] + (
            "..." if len(s.answer) > 60 else ""
        )
        intent_sym = "✅" if s.intent_matched else "❌"
        lines.append(
            f"| `{s.scenario_id}` | `{s.category}` | {s.faithfulness.score:.2f} | {s.answer_relevancy.score:.2f} | "
            f"{s.hallucination.score:.2f} | {s.completeness.score:.2f} | {intent_sym} | {ans_short} |"
        )

    return "\n".join(lines) + "\n"


def write_reports(
    report: EvalReport, out_dir: Path | str = "data/eval"
) -> tuple[Path, Path]:
    """Write JSON and Markdown baseline reports to out_dir."""
    p = Path(out_dir)
    p.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    json_path = p / f"eval_report_{stamp}.json"
    md_path = p / f"eval_report_{stamp}.md"

    json_path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    md_path.write_text(render_markdown_report(report), encoding="utf-8")
    return json_path, md_path
