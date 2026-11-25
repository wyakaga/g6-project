from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from app.ledger.repository import rows
from app.wiki import (
    WikiPage,
    WikiSourceRecord,
    compile_wiki_incremental,
    lint_wiki,
)

from .app import get_ctx
from .jobs import AppContext
from .schemas import CompileWikiBody

router = APIRouter(prefix="/wiki", tags=["wiki"])


@router.get("")
def list_wiki_pages(
    kind: str | None = Query(
        default=None, description="Filter kind: index, log, topic"
    ),
    ctx: AppContext = Depends(get_ctx),
) -> dict:
    pages = ctx.store.load_wiki_pages(kind=kind)
    return {
        "count": len(pages),
        "pages": pages,
    }


@router.get("/{slug}")
def get_wiki_page(
    slug: str,
    ctx: AppContext = Depends(get_ctx),
) -> dict:
    page = ctx.store.load_wiki_page(slug)
    if not page:
        raise HTTPException(
            status_code=404, detail=f"Halaman wiki '{slug}' tidak ditemukan"
        )
    return {"page": page}


@router.post("/compile")
def compile_wiki_endpoint(
    body: CompileWikiBody = CompileWikiBody(),
    ctx: AppContext = Depends(get_ctx),
) -> dict:
    doc_rows = rows(
        ctx.store,
        """SELECT d.id as doc_id, d.path, d.hash as file_hash, p.title, p.markdown,
                  COALESCE(p.images_found, 0) as images_found,
                  COALESCE(p.images_described, 0) as images_described
           FROM documents d
           LEFT JOIN policy_documents p ON d.id = p.doc_id
           WHERE d.doc_type = 'policy'""",
    )
    docs = [
        {
            "doc_id": r["doc_id"],
            "title": r["title"] or r["doc_id"],
            "markdown": r["markdown"] or "",
            "file_hash": r["file_hash"] or "",
            "page_count": 1,
        }
        for r in doc_rows
        if r["markdown"]
    ]

    existing_pages = [WikiPage.from_dict(p) for p in ctx.store.load_wiki_pages()]
    existing_sources = [
        WikiSourceRecord.from_dict(s) for s in ctx.store.load_wiki_sources()
    ]

    result = compile_wiki_incremental(
        documents=docs,
        existing_pages=existing_pages,
        existing_sources=existing_sources,
        llm=ctx.llm(),
        px=ctx.phoenix,
        force=body.force,
        wiki_dir=getattr(ctx.settings, "wiki_dir", ""),
    )

    ctx.store.save_wiki_state(
        pages=[p.to_dict() for p in result.pages],
        sources=[s.to_dict() for s in result.sources],
    )

    return {
        "ok": True,
        "pages_created": result.pages_created,
        "pages_updated": result.pages_updated,
        "pages_unchanged": result.pages_unchanged,
        "sources_processed": result.sources_processed,
        "total_pages": len(result.pages),
    }


@router.post("/lint")
def lint_wiki_endpoint(
    ctx: AppContext = Depends(get_ctx),
) -> dict:
    pages_data = ctx.store.load_wiki_pages()
    pages = [WikiPage.from_dict(p) for p in pages_data]
    report = lint_wiki(pages, llm=ctx.llm(), px=ctx.phoenix)
    return report.to_dict()
