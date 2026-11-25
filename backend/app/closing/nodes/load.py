from __future__ import annotations

from langgraph.runtime import Runtime

from app.domain import Issue

from ..context import ClosingContext
from app.ledger.repository import load_period
from ..state import ClosingState


def load(state: ClosingState, runtime: Runtime[ClosingContext]) -> dict:
    with runtime.context.px.tool("load_period", period=state["period"]) as span:
        data = load_period(runtime.context.store, state["period"])
        for key in ("bank_lines", "book_entries", "evidences"):
            span.set_attribute(f"ctb.n_{key}", len(data[key]))
    issues = []
    if not data["bank_lines"] and not data["book_entries"]:
        issues.append(
            Issue(
                doc_id=None,
                code="period_empty",
                message=f"nothing ingested for {state['period']}; run ingestion first",
            )
        )
    return {
        "bank_lines": data["bank_lines"],
        "statement_summaries": data["statement_summaries"],
        "book_entries": data["book_entries"],
        "evidences": data["evidences"],
        "review_answers": {"__rules__": data["rules"]} if data["rules"] else {},
        "issues": issues,
    }
