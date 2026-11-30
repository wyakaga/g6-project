from __future__ import annotations

from typing import TYPE_CHECKING, Any

from app.llm.client import traced_complete

from .models import WikiLintFinding, WikiLintReport, WikiPage

if TYPE_CHECKING:
    pass


def lint_wiki(
    pages: list[WikiPage],
    llm: Any | None = None,
    px: Any | None = None,
) -> WikiLintReport:
    """Run lint checks across compiled wiki pages:
    - broken links (wiki-links pointing to non-existent slugs)
    - unindexed topics (topic pages omitted from index.md)
    - missing citations (topics with no source document citations)
    - empty pages
    - orphan pages (topic pages with zero incoming links)
    - optional LLM contradiction check across policy rules
    """
    findings: list[WikiLintFinding] = []
    page_by_slug = {p.slug: p for p in pages}
    known_slugs = set(page_by_slug.keys())

    # Map incoming links
    incoming_links: dict[str, set[str]] = {slug: set() for slug in known_slugs}
    for page in pages:
        for link in page.outgoing_links:
            if link in incoming_links:
                incoming_links[link].add(page.slug)

    # 1. Index check
    index_page = page_by_slug.get("index")
    if index_page is None:
        findings.append(
            WikiLintFinding(
                severity="error",
                code="missing_index",
                slug="index",
                message="Halaman index.md tidak ditemukan.",
            )
        )
        indexed_slugs = set()
    else:
        indexed_slugs = set(index_page.outgoing_links)

    # 2. Per-page checks
    for page in pages:
        # Empty page check
        if not page.body_markdown.strip():
            findings.append(
                WikiLintFinding(
                    severity="error",
                    code="empty_page",
                    slug=page.slug,
                    message=f"Halaman [[{page.slug}]] kosong.",
                )
            )

        # Broken outgoing links
        for link in page.outgoing_links:
            if link not in known_slugs:
                findings.append(
                    WikiLintFinding(
                        severity="error",
                        code="broken_link",
                        slug=page.slug,
                        message=f"Pranala rusak [[{link}]] di halaman [[{page.slug}]].",
                    )
                )

        # Topic-specific checks
        if page.kind == "topic":
            if page.slug not in indexed_slugs:
                findings.append(
                    WikiLintFinding(
                        severity="warning",
                        code="unindexed_topic",
                        slug=page.slug,
                        message=f"Topik [[{page.slug}]] belum terdaftar di index.md.",
                    )
                )

            if not page.source_doc_ids:
                findings.append(
                    WikiLintFinding(
                        severity="warning",
                        code="missing_citation",
                        slug=page.slug,
                        message=f"Topik [[{page.slug}]] tidak memiliki rujukan dokumen sumber.",
                    )
                )

            # Orphan check: not linked by index nor any other page
            sources = incoming_links.get(page.slug, set())
            if not sources:
                findings.append(
                    WikiLintFinding(
                        severity="warning",
                        code="orphan_topic",
                        slug=page.slug,
                        message=f"Topik [[{page.slug}]] tidak memiliki rujukan masuk dari halaman lain.",
                    )
                )

    # 3. Optional LLM contradiction check
    if llm is not None and len([p for p in pages if p.kind == "topic"]) >= 2:
        try:
            topic_summaries = "\n\n".join(
                f"### {p.title} (slug: {p.slug})\n{p.body_markdown[:400]}"
                for p in pages
                if p.kind == "topic"
            )
            prompt = (
                "Periksa apakah ada kontradiksi aturan atau ketentuan antar topik SOP berikut. "
                "Jika ada kontradiksi nyata (misal batas nominal persetujuan atau alur yang berbenturan), "
                "sebutkan slug topik yang bertentangan dan penjelasannya singkat. "
                "Jika tidak ada kontradiksi, jawab 'TIDAK ADA KONTRADIKSI'.\n\n"
                f"{topic_summaries}"
            )
            messages = [{"role": "user", "content": prompt}]
            res = (
                traced_complete(px, "wiki_contradiction", llm, messages, max_tokens=300)
                if px is not None
                else llm.complete(messages, max_tokens=300)
            )
            response = res.text.strip()
            if response and "TIDAK ADA KONTRADIKSI" not in response.upper():
                findings.append(
                    WikiLintFinding(
                        severity="warning",
                        code="contradiction",
                        slug="index",
                        message=f"Potensi kontradiksi terdeteksi oleh LLM: {response[:200]}",
                    )
                )
        except Exception:
            pass

    errors = sum(1 for f in findings if f.severity == "error")
    warnings = sum(1 for f in findings if f.severity == "warning")
    ok = errors == 0
    summary = (
        f"{len(findings)} temuan ({errors} error, {warnings} warning)"
        if findings
        else "Wiki bersih, tidak ada temuan lint."
    )

    return WikiLintReport(findings=findings, ok=ok, summary=summary)
