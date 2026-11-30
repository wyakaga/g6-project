from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

from app.llm.client import traced_complete

from .markdown import slugify
from .models import WikiPage

if TYPE_CHECKING:
    from app.ingestion.store import IngestStore

_STOPWORDS = {
    "dan",
    "di",
    "ke",
    "dari",
    "yang",
    "untuk",
    "ini",
    "itu",
    "pada",
    "adalah",
    "apakah",
    "bagaimana",
    "apa",
    "berapa",
    "kapan",
    "dimana",
    "mengapa",
    "kenapa",
    "bisa",
    "dapat",
    "ada",
    "tidak",
    "bukan",
    "secara",
    "dengan",
    "atau",
    "oleh",
    "sebagai",
    "tentang",
    "sop",
    "kebijakan",
    "aturan",
    "lokality",
    "pt",
}


def has_compiled_wiki(store: IngestStore) -> bool:
    """Return True if the store contains compiled wiki topic pages."""
    try:
        pages = store.load_wiki_pages(kind="topic")
        return len(pages) > 0
    except Exception:
        return False


def _tokenize(text: str) -> list[str]:
    tokens = re.findall(r"[a-zA-Z0-9_\-]+", text.lower())
    return [t for t in tokens if len(t) >= 3 and t not in _STOPWORDS]


def search_wiki(
    store: IngestStore,
    question: str,
    llm: Any | None = None,
    px: Any | None = None,
    max_pages: int = 3,
) -> list[WikiPage]:
    """Retrieve relevant wiki topic pages using index navigation and 1-hop link expansion."""
    raw_pages = store.load_wiki_pages()
    if not raw_pages:
        return []

    pages = [WikiPage.from_dict(p) for p in raw_pages]
    topic_pages = [p for p in pages if p.kind == "topic"]
    if not topic_pages:
        return []

    topic_by_slug = {p.slug: p for p in topic_pages}
    selected_slugs: list[str] = []

    # 1. Attempt LLM index navigation if LLM is provided
    if llm is not None:
        try:
            topic_list = "\n".join(f"- {p.slug}: {p.title}" for p in topic_pages)
            prompt = (
                "Berikut adalah indeks topik SOP dan kebijakan akuntansi Lokality:\n"
                f"{topic_list}\n\n"
                f'Pertanyaan pengguna: "{question}"\n'
                "Pilih maksimal 3 slug topik yang paling relevan untuk menjawab pertanyaan di atas. "
                "Jawab HANYA daftar slug yang dipisahkan koma (contoh: rekonsiliasi-bank, pengeluaran-kas)."
            )
            messages = [{"role": "user", "content": prompt}]
            res = (
                traced_complete(px, "wiki_navigate", llm, messages, max_tokens=100)
                if px is not None
                else llm.complete(messages, max_tokens=100)
            )
            resp = res.text.strip()
            candidates = [slugify(s.strip()) for s in resp.split(",") if s.strip()]
            valid = [s for s in candidates if s in topic_by_slug]
            if valid:
                selected_slugs = valid[:max_pages]
        except Exception:
            selected_slugs = []

    # 2. Deterministic keyword scoring fallback / supplement
    if not selected_slugs:
        tokens = _tokenize(question)
        scored: list[tuple[int, WikiPage]] = []

        for p in topic_pages:
            score = 0
            title_lower = p.title.lower()
            slug_lower = p.slug.lower()
            body_lower = p.body_markdown.lower()

            for token in tokens:
                if token in title_lower:
                    score += 5
                if token in slug_lower:
                    score += 3
                if token in body_lower:
                    score += 1

            # Substring boost for exact term matching
            if any(term in question.lower() for term in [title_lower, slug_lower]):
                score += 10

            if score > 0:
                scored.append((score, p))

        scored.sort(key=lambda x: x[0], reverse=True)
        selected_slugs = [p.slug for _, p in scored[:max_pages]]

    if not selected_slugs:
        return []

    # 3. 1-hop link expansion
    expanded_slugs = list(selected_slugs)
    question_tokens = set(_tokenize(question))

    for slug in selected_slugs:
        page = topic_by_slug.get(slug)
        if not page:
            continue
        for out_link in page.outgoing_links:
            if out_link in topic_by_slug and out_link not in expanded_slugs:
                # Add if linked page matches question or seed title
                linked_page = topic_by_slug[out_link]
                linked_tokens = set(_tokenize(linked_page.title)) | set(
                    _tokenize(linked_page.slug)
                )
                if (
                    linked_tokens & question_tokens
                    or len(expanded_slugs) < max_pages + 1
                ):
                    expanded_slugs.append(out_link)
                    if len(expanded_slugs) >= max_pages + 1:
                        break

    return [topic_by_slug[s] for s in expanded_slugs if s in topic_by_slug]
