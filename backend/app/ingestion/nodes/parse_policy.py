from __future__ import annotations

from pathlib import Path

from langgraph.runtime import Runtime

from app.domain import Issue

from ..context import IngestContext
from ..ocr import group_lines, render_pdf_pages
from ..policy import PolicyMarkdown, docx_to_markdown, markdown_chunks, pdf_to_markdown
from ..state import IngestState, PolicyChunk, PolicyDocument


def ocr_markdown(path: str, title: str, ocr) -> PolicyMarkdown:
    pages = [ocr.read(image) for image in render_pdf_pages(path)]
    lines = [line for page in pages for line in group_lines(page)]
    return PolicyMarkdown(
        title=lines[0] if lines else title,
        text_lines=len(lines),
        markdown=f"# {lines[0] if lines else title}\n\n" + "\n".join(lines[1:]) + "\n",
    )


def parse_policy(state: IngestState, runtime: Runtime[IngestContext]) -> dict:
    px = runtime.context.px
    llm = runtime.context.llm
    ocr = runtime.context.ocr
    docs = [d for d in state["documents"] if d["doc_type"] == "policy"]
    documents: list[PolicyDocument] = []
    chunks: list[PolicyChunk] = []
    issues: list[Issue] = []

    with px.node("parse_policy", n_docs=len(docs)) as span:
        for d in docs:
            name = Path(d["path"]).name
            stem = Path(d["path"]).stem
            try:
                if d["mime"].endswith("wordprocessingml.document"):
                    converted = docx_to_markdown(d["path"], stem, llm, px)
                else:
                    converted = pdf_to_markdown(d["path"], stem, llm, px)
                    if (
                        converted.text_lines == 0
                        and converted.images_described == 0
                        and ocr is not None
                    ):
                        converted = ocr_markdown(d["path"], stem, ocr)
            except Exception as error:
                issues.append(
                    Issue(
                        doc_id=d["id"],
                        code="policy_unreadable",
                        message=f"{name}: {type(error).__name__}: {error}",
                    )
                )
                continue

            has_content = converted.text_lines > 0 or converted.images_described > 0
            pieces = markdown_chunks(converted.markdown) if has_content else []
            if not pieces:
                issues.append(
                    Issue(
                        doc_id=d["id"],
                        code="policy_empty",
                        message=f"{name}: no text found"
                        + ("" if ocr else " (scanned? OCR is off)"),
                    )
                )
                continue
            undescribed = converted.images_found - converted.images_described
            if undescribed > 0:
                reason = (
                    "LLM is off"
                    if llm is None
                    else "; ".join(converted.errors) or "description failed"
                )
                issues.append(
                    Issue(
                        doc_id=d["id"],
                        code="images_not_described",
                        message=f"{name}: {undescribed} image(s) not described ({reason})",
                    )
                )

            documents.append(
                PolicyDocument(
                    doc_id=d["id"],
                    title=converted.title,
                    markdown=converted.markdown,
                    images_found=converted.images_found,
                    images_described=converted.images_described,
                )
            )
            chunks += [
                PolicyChunk(
                    id=f"{d['id']}:{order}",
                    doc_id=d["id"],
                    title=converted.title,
                    section=section,
                    order=order,
                    text=text,
                )
                for order, (section, text) in enumerate(pieces, start=1)
            ]

        span.set_attribute("ctb.n_documents", len(documents))
        span.set_attribute("ctb.n_chunks", len(chunks))
        span.set_attribute("ctb.n_issues", len(issues))

    return {"policy_documents": documents, "policy_chunks": chunks, "issues": issues}
