from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import re
from typing import TYPE_CHECKING, Any

from .markdown import (
    append_log_markdown,
    extract_source_citations,
    extract_wiki_links,
    render_index_markdown,
    slugify,
    sync_wiki_to_dir,
)
from .models import WikiCompileResult, WikiPage, WikiSourceRecord

if TYPE_CHECKING:
    pass

_SECTION_HEADING_RE = re.compile(r"^(#{1,4})\s+(.+)$", re.MULTILINE)

# Common domain concepts for auto-cross-linking
COMMON_CONCEPTS = [
    ("rekonsiliasi-bank", "Rekonsiliasi Bank"),
    ("sop-rekonsiliasi-bank", "Rekonsiliasi Bank"),
    ("pengeluaran-kas", "Pengeluaran Kas"),
    ("sop-pengeluaran-kas", "Pengeluaran Kas"),
    ("kas-operasional", "Kas Operasional"),
    ("persetujuan-transaksi", "Persetujuan Transaksi"),
    ("kategori-biaya", "Kategori Biaya"),
    ("laporan-keuangan", "Laporan Keuangan"),
    ("bukti-transaksi", "Bukti Transaksi"),
]


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _hash_str(val: str) -> str:
    return hashlib.sha256(val.encode("utf-8")).hexdigest()


def _split_markdown_into_topics(
    doc_id: str,
    doc_title: str,
    markdown: str,
) -> list[tuple[str, str, str]]:
    """Split a policy markdown into topic sections: (slug, title, body).
    If the document has major sections, each section becomes a topic.
    Otherwise, the document itself is a topic.
    """
    headings = list(_SECTION_HEADING_RE.finditer(markdown))
    if len(headings) <= 1:
        slug = slugify(doc_title)
        return [(slug, doc_title, markdown)]

    topics: list[tuple[str, str, str]] = []
    # If there's intro text before the first heading, prepend it
    for i, match in enumerate(headings):
        title = match.group(2).strip()
        start = match.start()
        end = headings[i + 1].start() if i + 1 < len(headings) else len(markdown)
        section_content = markdown[start:end].strip()

        # Generate topic slug based on doc + section
        clean_section = slugify(title)
        clean_doc = slugify(doc_title)
        if clean_section == clean_doc:
            slug = clean_doc
        elif clean_section.startswith(f"{clean_doc}-"):
            slug = clean_section
        else:
            slug = f"{clean_doc}-{clean_section}"
        topics.append((slug, f"{doc_title}: {title}", section_content))

    return topics


def _inject_cross_links_and_citations(
    body: str,
    doc_id: str,
    doc_title: str,
    known_slugs: set[str],
) -> tuple[str, list[str], list[str]]:
    """Ensure body has source citation and cross-links to known topic slugs."""
    outgoing_links = set(extract_wiki_links(body))
    source_citations = set(extract_source_citations(body))

    # Add source citation at the end if not present
    if doc_id not in source_citations:
        citation_str = f"\n\n---\n**Rujukan Sumber:** [{doc_id} | {doc_title}]\n"
        body = body.rstrip() + citation_str
        source_citations.add(doc_id)

    # Interlink known concepts if mentioned in prose and not already linked
    for target_slug, label in COMMON_CONCEPTS:
        if target_slug in known_slugs and target_slug not in outgoing_links:
            pattern = re.compile(rf"\b({re.escape(label)})\b", re.IGNORECASE)
            if pattern.search(body):
                body = pattern.sub(rf"[[{target_slug}|\1]]", body, count=1)
                outgoing_links.add(target_slug)

    return body, sorted(outgoing_links), sorted(source_citations)


def compile_wiki_incremental(
    documents: list[dict],
    existing_pages: list[WikiPage],
    existing_sources: list[WikiSourceRecord],
    llm: Any | None = None,
    px: Any | None = None,
    force: bool = False,
    wiki_dir: str | None = None,
) -> WikiCompileResult:
    """Incrementally compile policy documents into structured WikiPages:
    - Skips documents whose markdown_hash hasn't changed unless force=True.
    - Extracts/synthesizes topic pages with wiki-links and citations.
    - Maintains master index.md and update log.md.
    - Synchronizes to disk if wiki_dir is configured.
    """
    now = _now_iso()
    source_map = {s.doc_id: s for s in existing_sources}
    page_map = {p.slug: p for p in existing_pages}

    docs_to_process: list[dict] = []
    unchanged_docs = 0

    for doc in documents:
        doc_id = doc.get("doc_id") or doc.get("id", "")
        markdown = doc.get("markdown", "")
        md_hash = _hash_str(markdown)
        prev_source = source_map.get(doc_id)

        if not force and prev_source and prev_source.markdown_hash == md_hash:
            unchanged_docs += 1
            continue

        docs_to_process.append({**doc, "doc_id": doc_id, "markdown_hash": md_hash})

    if not docs_to_process and not force and "index" in page_map:
        return WikiCompileResult(
            pages_created=0,
            pages_updated=0,
            pages_unchanged=len(existing_pages),
            sources_processed=0,
            pages=existing_pages,
            sources=existing_sources,
        )

    pages_created = 0
    pages_updated = 0
    updated_sources = list(existing_sources)
    log_changes: list[str] = []

    # Pre-populate known slugs
    known_slugs = set(page_map.keys())

    # Process documents
    for doc in docs_to_process:
        doc_id = doc["doc_id"]
        doc_title = doc.get("title") or doc_id
        markdown = doc.get("markdown", "")
        md_hash = doc["markdown_hash"]

        sections = _split_markdown_into_topics(doc_id, doc_title, markdown)
        for slug, title, raw_body in sections:
            known_slugs.add(slug)

        for slug, title, raw_body in sections:
            body, out_links, src_ids = _inject_cross_links_and_citations(
                raw_body, doc_id, doc_title, known_slugs
            )

            if slug in page_map:
                existing = page_map[slug]
                # Merge links and sources
                merged_links = sorted(set(existing.outgoing_links) | set(out_links))
                merged_sources = sorted(set(existing.source_doc_ids) | set(src_ids))
                updated_page = WikiPage(
                    slug=slug,
                    title=title,
                    kind="topic",
                    body_markdown=body,
                    outgoing_links=merged_links,
                    source_doc_ids=merged_sources,
                    version=existing.version + 1,
                    created_at=existing.created_at or now,
                    updated_at=now,
                )
                page_map[slug] = updated_page
                pages_updated += 1
                log_changes.append(
                    f"Pembaruan topik [[{slug}|{title}]] dari dokumen `{doc_title}`"
                )
            else:
                new_page = WikiPage(
                    slug=slug,
                    title=title,
                    kind="topic",
                    body_markdown=body,
                    outgoing_links=out_links,
                    source_doc_ids=src_ids,
                    version=1,
                    created_at=now,
                    updated_at=now,
                )
                page_map[slug] = new_page
                pages_created += 1
                log_changes.append(
                    f"Kompilasi topik baru [[{slug}|{title}]] dari dokumen `{doc_title}`"
                )

        # Update or record source
        src_rec = WikiSourceRecord(
            doc_id=doc_id,
            file_hash=doc.get("file_hash") or doc.get("hash", ""),
            markdown_hash=md_hash,
            page_count=int(doc.get("page_count", 1)),
            synced_at=now,
        )
        updated_sources = [s for s in updated_sources if s.doc_id != doc_id] + [src_rec]

    # Re-render Index page
    topic_pages = [p for p in page_map.values() if p.kind == "topic"]
    index_md = render_index_markdown(topic_pages)
    index_links = extract_wiki_links(index_md)

    if "index" in page_map:
        existing_index = page_map["index"]
        page_map["index"] = WikiPage(
            slug="index",
            title="Indeks SOP dan Kebijakan Akuntansi Lokality",
            kind="index",
            body_markdown=index_md,
            outgoing_links=index_links,
            source_doc_ids=[],
            version=existing_index.version + 1,
            created_at=existing_index.created_at or now,
            updated_at=now,
        )
        pages_updated += 1
    else:
        page_map["index"] = WikiPage(
            slug="index",
            title="Indeks SOP dan Kebijakan Akuntansi Lokality",
            kind="index",
            body_markdown=index_md,
            outgoing_links=index_links,
            source_doc_ids=[],
            version=1,
            created_at=now,
            updated_at=now,
        )
        pages_created += 1

    # Update Log page
    existing_log_body = page_map["log"].body_markdown if "log" in page_map else ""
    if not log_changes:
        log_changes = ["Pemeriksaan kompilasi: seluruh dokumen wiki termutakhirkan."]

    new_log_body = append_log_markdown(existing_log_body, now[:19], log_changes)
    log_links = extract_wiki_links(new_log_body)

    if "log" in page_map:
        existing_log = page_map["log"]
        page_map["log"] = WikiPage(
            slug="log",
            title="Catatan Pembaruan Wiki",
            kind="log",
            body_markdown=new_log_body,
            outgoing_links=log_links,
            source_doc_ids=[],
            version=existing_log.version + 1,
            created_at=existing_log.created_at or now,
            updated_at=now,
        )
        pages_updated += 1
    else:
        page_map["log"] = WikiPage(
            slug="log",
            title="Catatan Pembaruan Wiki",
            kind="log",
            body_markdown=new_log_body,
            outgoing_links=log_links,
            source_doc_ids=[],
            version=1,
            created_at=now,
            updated_at=now,
        )
        pages_created += 1

    all_pages = list(page_map.values())

    # Optional export to disk
    if wiki_dir:
        sync_wiki_to_dir(all_pages, wiki_dir)

    return WikiCompileResult(
        pages_created=pages_created,
        pages_updated=pages_updated,
        pages_unchanged=unchanged_docs,
        sources_processed=len(docs_to_process),
        pages=all_pages,
        sources=updated_sources,
    )
