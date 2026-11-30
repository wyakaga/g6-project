from __future__ import annotations

import re
import unicodedata
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .models import WikiPage

_SLUG_CLEANUP = re.compile(r"[^a-z0-9]+")
_CODE_FENCE_RE = re.compile(r"```.*?```", re.DOTALL)
_INLINE_CODE_RE = re.compile(r"`[^`]+`")
_WIKI_LINK_RE = re.compile(r"\[\[([^\]\|]+)(?:\|[^\]]+)?\]\]")
_SOURCE_CITATION_RE = re.compile(
    r"(?<!\[)\[([a-zA-Z0-9_\-\.]+)(?:\s*\|\s*[^\]]+)?\](?!\])"
)


def slugify(text: str) -> str:
    """Normalize a title or text into a clean URL-friendly wiki slug."""
    normalized = unicodedata.normalize("NFKD", text)
    cleaned = _SLUG_CLEANUP.sub("-", normalized.lower()).strip("-")
    return cleaned or "halaman"


def extract_wiki_links(text: str) -> list[str]:
    """Extract all [[target]] or [[target|label]] links as normalized slugs."""
    cleaned = _INLINE_CODE_RE.sub("", _CODE_FENCE_RE.sub("", text))
    seen: set[str] = set()
    links: list[str] = []
    for match in _WIKI_LINK_RE.finditer(cleaned):
        target = match.group(1).strip()
        slug = slugify(target)
        if slug and slug not in seen:
            seen.add(slug)
            links.append(slug)
    return links


def extract_source_citations(text: str) -> list[str]:
    """Extract source document IDs from citations like [doc_id | Title § Section]."""
    seen: set[str] = set()
    citations: list[str] = []
    for match in _SOURCE_CITATION_RE.finditer(text):
        doc_id = match.group(1).strip()
        # Filter out common markdown tokens or words that look like links
        if doc_id.lower() in {"x", "v", "i", "ii", "iii", "http", "https"}:
            continue
        if doc_id and doc_id not in seen:
            seen.add(doc_id)
            citations.append(doc_id)
    return citations


def render_index_markdown(topics: list[WikiPage]) -> str:
    """Render the master wiki index (index.md) linking all topic pages."""
    sorted_topics = sorted(topics, key=lambda p: p.title.lower() if p.title else p.slug)
    lines: list[str] = [
        "# Indeks SOP dan Kebijakan Akuntansi Lokality",
        "",
        "Kompilasi wiki terstruktur untuk Standard Operating Procedure (SOP), "
        "kebijakan keuangan, dan petunjuk teknis PT Lokal Komoditi Indonesia (Lokality).",
        "",
        "## Daftar Topik Kebijakan",
        "",
    ]

    if not sorted_topics:
        lines.append("_Belum ada topik kebijakan yang terkompilasi._")
    else:
        for topic in sorted_topics:
            summary = ""
            for block in topic.body_markdown.split("\n\n"):
                stripped = block.strip()
                if stripped and not stripped.startswith("#"):
                    summary = stripped.split("\n")[0][:120].strip()
                    break
            summary_suffix = f" — {summary}..." if summary else ""
            lines.append(f"- [[{topic.slug}|{topic.title}]]{summary_suffix}")

    lines.extend(
        [
            "",
            "## Petunjuk Navigasi",
            "- Pranala wiki ditulis dalam format `[[slug|Judul]]`.",
            "- Rujukan dokumen sumber ditulis dalam format `[doc_id | Judul Dokumen § Bagian]`.",
            "- Gunakan catatan pembaruan di [[log|Catatan Pembaruan]] untuk riwayat perubahan.",
            "",
        ]
    )
    return "\n".join(lines)


def append_log_markdown(existing_log: str, timestamp: str, changes: list[str]) -> str:
    """Append a new log entry to log.md."""
    header = "# Catatan Pembaruan Wiki SOP\n\nRiwayat pembaruan kompilasi dokumen kebijakan.\n\n"
    body = existing_log.strip()
    if not body.startswith("# Catatan Pembaruan"):
        body = header + body

    entry_lines = [f"## [{timestamp}]"]
    for change in changes:
        entry_lines.append(f"- {change}")
    entry_lines.append("")

    return f"{body.rstrip()}\n\n" + "\n".join(entry_lines)


def sync_wiki_to_dir(pages: list[WikiPage], target_dir: str | Path) -> None:
    """Sync wiki pages to disk as Markdown files (index.md, log.md, topics/*.md)."""
    base_path = Path(target_dir)
    base_path.mkdir(parents=True, exist_ok=True)
    topics_dir = base_path / "topics"
    topics_dir.mkdir(parents=True, exist_ok=True)

    for page in pages:
        if page.kind == "index":
            file_path = base_path / "index.md"
        elif page.kind == "log":
            file_path = base_path / "log.md"
        else:
            file_path = topics_dir / f"{page.slug}.md"

        file_path.write_text(page.body_markdown, encoding="utf-8")
