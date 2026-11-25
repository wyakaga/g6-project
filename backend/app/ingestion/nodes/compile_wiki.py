from __future__ import annotations

from langgraph.runtime import Runtime

from app.wiki import (
    WikiPage,
    WikiSourceRecord,
    compile_wiki_incremental,
)

from ..context import IngestContext
from ..state import IngestState


def compile_wiki(state: IngestState, runtime: Runtime[IngestContext]) -> dict:
    ctx = runtime.context
    store = ctx.store
    docs = state.get("policy_documents", [])

    if not docs:
        return {"wiki_pages": [], "wiki_sources": []}

    with ctx.px.node("compile_wiki", n_docs=len(docs)) as span:
        existing_pages: list[WikiPage] = []
        existing_sources: list[WikiSourceRecord] = []
        if store is not None:
            existing_pages = [WikiPage.from_dict(p) for p in store.load_wiki_pages()]
            existing_sources = [
                WikiSourceRecord.from_dict(s) for s in store.load_wiki_sources()
            ]

        result = compile_wiki_incremental(
            documents=docs,
            existing_pages=existing_pages,
            existing_sources=existing_sources,
            llm=ctx.llm,
            px=ctx.px,
            wiki_dir=ctx.wiki_dir,
        )

        span.set_attribute("ctb.pages_created", result.pages_created)
        span.set_attribute("ctb.pages_updated", result.pages_updated)
        span.set_attribute("ctb.pages_unchanged", result.pages_unchanged)
        span.set_attribute("ctb.total_pages", len(result.pages))

    return {
        "wiki_pages": [p.to_dict() for p in result.pages],
        "wiki_sources": [s.to_dict() for s in result.sources],
    }
