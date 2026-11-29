from __future__ import annotations

import json

from langgraph.runtime import Runtime

from app.closing.report import rupiah, unsupported_numbers
from app.domain import Issue
from app.llm.client import traced_complete

from ..context import ChatContext
from ..persona import PERSONA
from ..queries import run_query
from ..state import ChatState

PROMPT = (
    PERSONA + "\n\n"
    "Jawab pertanyaan pengguna dalam bahasa Indonesia, singkat (maksimal 3 kalimat), HANYA memakai angka dari JSON "
    "hasil query. Tulis rupiah lengkap seperti Rp4.125.000. Jangan menghitung angka baru. Jika JSON berisi 'error', "
    "jelaskan bahwa datanya belum tersedia.\n\nPertanyaan: {question}\n\nHasil query:\n{facts}"
)


def template_answer(facts: dict) -> str:
    if "error" in facts:
        return f"Maaf, {facts['error']}."
    parts = []
    for name, value in facts.items():
        if isinstance(value, bool) or name == "periode":
            continue
        if isinstance(value, int):
            parts.append(
                f"{name.replace('_', ' ')}: {rupiah(value) if abs(value) >= 1000 else value}"
            )
    return (
        f"Periode {facts.get('periode')}: " + "; ".join(parts) + "."
        if parts
        else json.dumps(facts, ensure_ascii=False)
    )


def hitung(state: ChatState, runtime: Runtime[ChatContext]) -> dict:
    ctx = runtime.context
    with ctx.px.tool("query", query_id=state.get("query_id")) as span:
        facts = run_query(
            ctx.store,
            state.get("query_id") or "laba_rugi",
            state.get("params", {}),
            state.get("period"),
        )
        span.set_attribute("ctb.has_error", "error" in facts)
    issues: list[Issue] = []
    answer = None
    if ctx.llm is not None and "error" not in facts:
        feedback = ""
        for _ in range(2):
            try:
                text = traced_complete(
                    ctx.px,
                    "answer_writer",
                    ctx.llm,
                    [
                        {
                            "role": "user",
                            "content": PROMPT.format(
                                question=state["message"],
                                facts=json.dumps(
                                    facts, ensure_ascii=False, default=str
                                ),
                            )
                            + feedback,
                        }
                    ],
                    max_tokens=4000,
                ).text.strip()
            except Exception as error:
                issues.append(
                    Issue(doc_id=None, code="llm_error", message=f"answer: {error}")
                )
                break
            bad = unsupported_numbers(text, facts)
            if text and not bad:
                answer = text
                break
            feedback = f"\n\nJangan pakai angka ini karena tidak ada di hasil query: {', '.join(bad)}"
        if answer is None and not issues:
            issues.append(
                Issue(
                    doc_id=None,
                    code="number_gate_fallback",
                    message="answer used unsupported numbers",
                )
            )
    query_id = state.get("query_id") or "laba_rugi"
    retrieved_context = [
        {
            "source_type": "query_error" if "error" in facts else "query_facts",
            "label": f"query:{query_id}",
            "content": (
                str(facts.get("error"))
                if "error" in facts
                else json.dumps(facts, ensure_ascii=False, default=str)
            ),
            "metadata": {
                "query_id": query_id,
                "params": state.get("params", {}),
                "period": state.get("period"),
            },
        }
    ]
    return {
        "facts": facts,
        "answer": answer or template_answer(facts),
        "issues": issues,
        "retrieved_context": retrieved_context,
    }
