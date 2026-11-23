from __future__ import annotations

from pathlib import Path

from langgraph.runtime import Runtime

from app.domain import Issue

from ..context import IngestContext
from ..ocr import group_lines
from ..receipt import parse_receipt
from ..state import Evidence, IngestState


def read_receipt(state: IngestState, runtime: Runtime[IngestContext]) -> dict:
    px = runtime.context.px
    ocr = runtime.context.ocr
    docs = [d for d in state["documents"] if d["doc_type"] == "bukti"]
    evidences: list[Evidence] = []
    issues: list[Issue] = []

    with px.node("read_receipt", n_docs=len(docs)) as span:
        if ocr is None:
            if docs:
                issues.append(Issue(
                    doc_id=None, code="ocr_unavailable",
                    message=f"{len(docs)} receipt photos not read: no OCR engine configured",
                ))
        else:
            for d in docs:
                try:
                    with px.tool("ocr_receipt", doc_id=d["id"]):
                        page = ocr.read(Path(d["path"]).read_bytes())
                except Exception as error:
                    issues.append(Issue(
                        doc_id=d["id"], code="ocr_failed",
                        message=f"{Path(d['path']).name}: {type(error).__name__}: {error}",
                    ))
                    continue

                evidence = parse_receipt(d["id"], group_lines(page))
                if evidence is None:
                    issues.append(Issue(
                        doc_id=d["id"], code="receipt_unreadable",
                        message=f"{Path(d['path']).name}: no text found",
                    ))
                    continue
                evidences.append(evidence)

        span.set_attribute("ctb.n_evidences", len(evidences))
        span.set_attribute("ctb.n_issues", len(issues))

    return {"evidences": evidences, "issues": issues}
