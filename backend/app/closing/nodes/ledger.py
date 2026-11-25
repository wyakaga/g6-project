from __future__ import annotations

from langgraph.runtime import Runtime

from app.domain import Issue

from ..context import ClosingContext
from app.ledger.pnl import build_ledger, check_invariants, compute_pnl
from ..state import ClosingState


def ledger(state: ClosingState, runtime: Runtime[ClosingContext]) -> dict:
    with runtime.context.px.gate("ledger_pnl", passed=True) as span:
        entries = build_ledger(state.get("transactions", []))
        pnl = compute_pnl(entries)
        invariants = check_invariants(
            entries, pnl, state.get("statement_summaries", [])
        )
        passed = all(i["passed"] for i in invariants)
        span.set_attribute("ctb.passed", passed)
        span.set_attribute("ctb.net_profit", pnl["net_profit"])
    issues = [
        Issue(
            doc_id=None, code="invariant_failed", message=f"{i['name']}: {i['detail']}"
        )
        for i in invariants
        if not i["passed"]
    ]
    return {"ledger": entries, "pnl": pnl, "invariants": invariants, "issues": issues}


def invariants_passed(state: ClosingState) -> str:
    return (
        "report" if all(i["passed"] for i in state.get("invariants", [])) else "audit"
    )
