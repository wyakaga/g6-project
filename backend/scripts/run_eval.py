#!/usr/bin/env python3
"""CLI script to run LLM/RAG evaluation and report baseline scores."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Add backend directory to path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.eval.fixtures import build_eval_store
from app.eval.runner import (
    evaluate_suite,
    load_dataset,
    render_markdown_report,
    write_reports,
)
from app.ingestion.store import IngestStore
from app.llm.factory import build_embedder, build_judge, build_llm
from app.rag.embedder import HashingEmbedder


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run 4-metric LLM/RAG evaluation suite for Tanya Data chatbot."
    )
    parser.add_argument(
        "--dataset",
        help="Path to golden dataset JSON (default: app/eval/golden_dataset.json)",
    )
    parser.add_argument(
        "--db", help="Path to SQLite/Postgres DB (default: build synthetic eval store)"
    )
    parser.add_argument(
        "--out-dir",
        default="data/eval",
        help="Directory to save eval reports (default: data/eval)",
    )
    parser.add_argument("--scenarios", help="Comma-separated scenario IDs to run")
    parser.add_argument(
        "--no-llm",
        action="store_true",
        help="Run offline deterministic checks without LLM",
    )
    parser.add_argument(
        "--no-jev", action="store_true", help="Disable Jev judge (use LLM fallback)"
    )
    parser.add_argument(
        "--hashing-embedder",
        action="store_true",
        help="Use deterministic HashingEmbedder",
    )
    parser.add_argument(
        "--no-wiki",
        action="store_true",
        help="Run without seeding wiki into eval store (pre-wiki baseline)",
    )
    parser.add_argument(
        "--min-faithfulness",
        type=float,
        default=None,
        help="Fail if overall faithfulness < threshold",
    )
    parser.add_argument(
        "--min-relevancy",
        type=float,
        default=None,
        help="Fail if overall relevancy < threshold",
    )
    parser.add_argument(
        "--max-hallucination",
        type=float,
        default=None,
        help="Fail if overall hallucination > threshold",
    )
    parser.add_argument(
        "--min-completeness",
        type=float,
        default=None,
        help="Fail if overall completeness < threshold",
    )

    args = parser.parse_args()

    # 1. Load dataset
    scenarios = load_dataset(args.dataset)
    if args.scenarios:
        selected = {s.strip() for s in args.scenarios.split(",") if s.strip()}
        scenarios = [s for s in scenarios if s.id in selected]
        if not scenarios:
            print(f"Error: no scenarios found matching {args.scenarios}")
            return 1

    print(f"Loaded {len(scenarios)} evaluation scenarios.")

    # 2. Setup embedder & store
    if args.hashing_embedder or args.no_llm:
        embedder = HashingEmbedder()
    else:
        embedder = build_embedder()

    own_store = False
    if args.db:
        print(f"Using database: {args.db}")
        store = IngestStore(args.db)
    else:
        print(
            f"Building seeded anonymized evaluation fixture (seed_wiki={not args.no_wiki})..."
        )
        store = build_eval_store(embedder=embedder, seed_wiki=not args.no_wiki)
        own_store = True

    # 3. Setup models
    llm = build_llm(store, enabled=not args.no_llm)
    judge = build_judge(store, enabled=not (args.no_llm or args.no_jev))

    mode = "offline" if args.no_llm else "live"
    print(
        f"Starting evaluation (mode={mode}, llm={getattr(llm, 'model', 'none')}, judge={getattr(judge, 'model', 'none')})...\n"
    )

    try:
        report = evaluate_suite(
            scenarios=scenarios,
            store=store,
            llm=llm,
            judge=judge,
            embedder=embedder,
            mode=mode,
            seed_wiki=not args.no_wiki,
        )
    finally:
        if own_store:
            store.close()

    # 4. Print and write reports
    rendered = render_markdown_report(report)
    print(rendered)

    json_path, md_path = write_reports(report, out_dir=args.out_dir)
    print(f"Evaluation report written to:\n  - {json_path}\n  - {md_path}")

    # 5. Threshold checks
    failed_thresholds: list[str] = []
    means = report.overall_means
    if args.min_faithfulness is not None and means.faithfulness < args.min_faithfulness:
        failed_thresholds.append(
            f"Faithfulness {means.faithfulness:.4f} < {args.min_faithfulness}"
        )
    if args.min_relevancy is not None and means.answer_relevancy < args.min_relevancy:
        failed_thresholds.append(
            f"Answer Relevancy {means.answer_relevancy:.4f} < {args.min_relevancy}"
        )
    if (
        args.max_hallucination is not None
        and means.hallucination > args.max_hallucination
    ):
        failed_thresholds.append(
            f"Hallucination {means.hallucination:.4f} > {args.max_hallucination}"
        )
    if args.min_completeness is not None and means.completeness < args.min_completeness:
        failed_thresholds.append(
            f"Completeness {means.completeness:.4f} < {args.min_completeness}"
        )

    if failed_thresholds:
        print("\nThreshold violations:")
        for ft in failed_thresholds:
            print(f"  ❌ {ft}")
        return 2

    return 0


if __name__ == "__main__":
    sys.exit(main())
