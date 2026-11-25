from __future__ import annotations

from langgraph.runtime import Runtime

from app.domain import Issue
from app.rag.embedder import embed_texts

from ..context import IngestContext
from ..state import IngestState, PolicyChunk


def chunk_text_for_embedding(chunk: PolicyChunk) -> str:
    return " | ".join(
        part for part in (chunk["title"], chunk["section"], chunk["text"]) if part
    )


def embed_policy(state: IngestState, runtime: Runtime[IngestContext]) -> dict:
    embedder = runtime.context.embedder
    chunks = state.get("policy_chunks", [])
    if not chunks:
        return {}
    if embedder is None:
        return {
            "issues": [
                Issue(
                    doc_id=None,
                    code="embedding_off",
                    message=f"{len(chunks)} policy chunks stored without embeddings",
                )
            ]
        }

    with runtime.context.px.tool(
        "embed_policy", n_chunks=len(chunks), model=embedder.name
    ) as span:
        try:
            vectors, used_model = embed_texts(
                embedder, [chunk_text_for_embedding(c) for c in chunks]
            )
        except Exception as error:
            span.set_attribute("ctb.error_class", type(error).__name__)
            return {
                "issues": [
                    Issue(
                        doc_id=None,
                        code="embedding_failed",
                        message=f"{type(error).__name__}: {error}",
                    )
                ]
            }
        span.set_attribute("ctb.embed_model", used_model)
        embedded = [
            PolicyChunk(**{**c, "embedding": v, "embed_model": used_model})
            for c, v in zip(chunks, vectors)
        ]
        span.set_attribute("ctb.dimensions", len(vectors[0]) if vectors else 0)
    return {"policy_chunks": embedded}
