from __future__ import annotations

from langgraph.runtime import Runtime
from langgraph.types import interrupt

from app.ledger.categories import BY_NAME, prompt_list
from app.domain import Issue

from ..categorize import assign, learned_key
from ..context import ClosingContext
from app.ledger.repository import save_rules
from ..state import ClosingState


def review_item(t: dict) -> dict:
    return {
        "id": t["id"],
        "date": t["date"],
        "account": t["account"],
        "direction": t["direction"],
        "amount": t["amount"],
        "description": t["description"],
        "notes": t["notes"][:4],
        "suggestion": t["category"],
        "confidence": t["confidence"],
        "reason": t["reason"],
    }


def review(state: ClosingState, runtime: Runtime[ClosingContext]) -> dict:
    queue = state.get("review_queue", [])
    transactions = state.get("transactions", [])
    if not queue:
        return {}
    by_id = {t["id"]: t for t in transactions}
    if runtime.context.auto_accept_review:
        for tid in queue:
            by_id[tid]["reason"] = (
                f"{by_id[tid]['reason'] or ''} (diterima otomatis tanpa tinjauan)".strip()
            )
        return {
            "review_queue": [],
            "issues": [
                Issue(
                    doc_id=None,
                    code="review_auto_accepted",
                    message=f"{len(queue)} low-confidence categories accepted without PIC review",
                )
            ],
        }

    answers = interrupt(
        {
            "question": "Pilih kategori untuk transaksi berikut (jawab {id: kategori}).",
            "categories": prompt_list(),
            "items": [review_item(by_id[tid]) for tid in queue],
        }
    )
    issues: list[Issue] = []
    rules: dict[str, str] = {}
    for tid in queue:
        chosen = (answers or {}).get(tid)
        if chosen in BY_NAME:
            t = by_id[tid]
            assign(t, chosen, 1.0, "pic", "dipilih PIC")
            key = learned_key(t)
            if key:
                rules[key] = chosen
        else:
            issues.append(
                Issue(
                    doc_id=None,
                    code="review_unanswered",
                    message=f"{tid}: no valid category given, kept '{by_id[tid]['category']}'",
                )
            )
    if rules:
        save_rules(runtime.context.store, rules)
    return {"transactions": transactions, "review_queue": [], "issues": issues}
