from __future__ import annotations

from collections import Counter

from langgraph.runtime import Runtime

from app.domain import Issue

from ..context import ClosingContext
from ..report import build_facts, template_report, unsupported_numbers, write_report
from ..state import ClosingState, Verdict

MAX_ATTEMPTS = 2


def counts(state: ClosingState) -> dict:
    transactions = state.get("transactions", [])
    sources = Counter(t["category_source"] for t in transactions)
    return {
        "jumlah_transaksi": len(transactions),
        "transaksi_dengan_bukti": sum(1 for t in transactions if t["evidence_ids"]),
        "transaksi_ditinjau": sources.get("pic", 0)
        + len(state.get("review_queue", [])),
        "transfer_antar_rekening": sum(
            1 for t in transactions if t["kind"] == "internal_transfer"
        ),
    }


def report(state: ClosingState, runtime: Runtime[ClosingContext]) -> dict:
    facts = build_facts(state["period"], state["pnl"], counts(state))
    llm = runtime.context.llm
    issues: list[Issue] = []
    attempts = 0
    text = None
    bad: list[str] = []
    with runtime.context.px.gate("verifier", passed=True) as span:
        if llm is not None:
            feedback = None
            while attempts < MAX_ATTEMPTS:
                attempts += 1
                try:
                    candidate = write_report(llm, runtime.context.px, facts, feedback)
                except Exception as error:
                    issues.append(
                        Issue(doc_id=None, code="llm_error", message=f"report: {error}")
                    )
                    break
                bad = unsupported_numbers(candidate, facts)
                if candidate.strip() and not bad:
                    text = candidate.strip()
                    break
                feedback = ", ".join(bad) or "teks kosong"
        used_template = text is None
        if used_template:
            text = template_report(facts)
            if attempts:
                issues.append(
                    Issue(
                        doc_id=None,
                        code="number_gate_fallback",
                        message=f"narrative used numbers not in the facts ({', '.join(bad)}); "
                        "template used instead",
                    )
                )
        final_bad = unsupported_numbers(text, facts)
        verdict = Verdict(
            passed=not final_bad,
            unsupported_numbers=final_bad,
            attempts=attempts,
            used_template=used_template,
        )
        span.set_attribute("ctb.passed", verdict["passed"])
        span.set_attribute("ctb.attempts", attempts)
        span.set_attribute("ctb.used_template", used_template)
    return {"report": text, "verdict": verdict, "issues": issues}
