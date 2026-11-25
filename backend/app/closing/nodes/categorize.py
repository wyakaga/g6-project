from __future__ import annotations

from collections import Counter

from langgraph.runtime import Runtime

from app.ledger.categories import FALLBACK
from app.domain import Issue

from ..categorize import (
    apply_rules,
    assign,
    categorize_with_judge,
    categorize_with_llm,
    needs_review,
)
from ..context import ClosingContext
from ..state import ClosingState


def categorize(state: ClosingState, runtime: Runtime[ClosingContext]) -> dict:
    transactions = state.get("transactions", [])
    learned = state.get("review_answers", {}).get("__rules__", {})
    issues: list[Issue] = []
    with runtime.context.px.node(
        "categorize", n_transactions=len(transactions)
    ) as span:
        pending = apply_rules(transactions, learned)
        if pending and runtime.context.judge is not None:
            errors = categorize_with_judge(
                runtime.context.judge, runtime.context.px, pending
            )
            issues += [Issue(doc_id=None, code="jev_error", message=e) for e in errors]
        elif pending and runtime.context.llm is not None:
            errors = categorize_with_llm(
                runtime.context.llm, runtime.context.px, pending
            )
            issues += [Issue(doc_id=None, code="llm_error", message=e) for e in errors]
        elif pending:
            for t in pending:
                assign(t, FALLBACK, 0.0, "fallback", "LLM tidak aktif")
            issues.append(
                Issue(
                    doc_id=None,
                    code="llm_off",
                    message=f"{len(pending)} transactions need a category but the LLM is off",
                )
            )
        queue = [t["id"] for t in transactions if needs_review(t)]
        for source, n in Counter(t["category_source"] for t in transactions).items():
            span.set_attribute(f"ctb.source.{source}", n)
        span.set_attribute("ctb.n_review", len(queue))
    return {"transactions": transactions, "review_queue": queue, "issues": issues}
