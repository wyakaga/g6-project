from __future__ import annotations

from collections import Counter

from langgraph.runtime import Runtime

from ..context import ClosingContext
from app.ledger.matching import (
    mark_internal_transfers,
    match_books_to_bank,
    match_evidences,
)
from ..state import ClosingState


def reconcile(state: ClosingState, runtime: Runtime[ClosingContext]) -> dict:
    with runtime.context.px.tool("reconcile") as span:
        transactions, issues = match_books_to_bank(
            state.get("bank_lines", []), state.get("book_entries", [])
        )
        transactions, evidence_issues = match_evidences(
            transactions, state.get("evidences", [])
        )
        issues += evidence_issues
        transfers = mark_internal_transfers(transactions)
        span.set_attribute("ctb.n_transactions", len(transactions))
        span.set_attribute("ctb.n_internal_transfers", transfers)
        span.set_attribute(
            "ctb.n_with_evidence", sum(1 for t in transactions if t["evidence_ids"])
        )
        for code, n in Counter(i["code"] for i in issues).items():
            span.set_attribute(f"ctb.issues.{code}", n)
    return {"transactions": transactions, "issues": issues}
