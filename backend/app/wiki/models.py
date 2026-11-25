from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal


@dataclass
class WikiPage:
    slug: str
    title: str
    kind: Literal["index", "log", "topic"]
    body_markdown: str
    outgoing_links: list[str] = field(default_factory=list)
    source_doc_ids: list[str] = field(default_factory=list)
    version: int = 1
    created_at: str = ""
    updated_at: str = ""

    def to_dict(self) -> dict:
        return {
            "slug": self.slug,
            "title": self.title,
            "kind": self.kind,
            "markdown": self.body_markdown,
            "body_markdown": self.body_markdown,
            "summary": self.body_markdown[:150].strip(),
            "outbound_links": list(self.outgoing_links),
            "outgoing_links": list(self.outgoing_links),
            "source_doc_ids": list(self.source_doc_ids),
            "version": self.version,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: dict) -> WikiPage:
        return cls(
            slug=data["slug"],
            title=data.get("title", ""),
            kind=data.get("kind", "topic"),
            body_markdown=data.get("body_markdown") or data.get("markdown") or "",
            outgoing_links=list(
                data.get("outgoing_links") or data.get("outbound_links") or []
            ),
            source_doc_ids=list(data.get("source_doc_ids") or []),
            version=int(data.get("version", 1)),
            created_at=data.get("created_at", ""),
            updated_at=data.get("updated_at", ""),
        )


@dataclass
class WikiSourceRecord:
    doc_id: str
    file_hash: str
    markdown_hash: str
    page_count: int
    title: str = ""
    synced_at: str = ""
    topic_slugs: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "doc_id": self.doc_id,
            "title": self.title,
            "file_hash": self.file_hash,
            "markdown_hash": self.markdown_hash,
            "page_count": self.page_count,
            "compiled_at": self.synced_at,
            "synced_at": self.synced_at,
            "topic_slugs": list(self.topic_slugs),
        }

    @classmethod
    def from_dict(cls, data: dict) -> WikiSourceRecord:
        return cls(
            doc_id=data["doc_id"],
            title=data.get("title", ""),
            file_hash=data.get("file_hash", ""),
            markdown_hash=data.get("markdown_hash", ""),
            page_count=int(data.get("page_count", 0)),
            synced_at=data.get("compiled_at") or data.get("synced_at", ""),
            topic_slugs=list(data.get("topic_slugs") or []),
        )


@dataclass
class WikiLintFinding:
    severity: Literal["error", "warning"]
    code: str
    slug: str
    message: str

    def to_dict(self) -> dict:
        return {
            "severity": self.severity,
            "code": self.code,
            "slug": self.slug,
            "message": self.message,
        }


@dataclass
class WikiLintReport:
    findings: list[WikiLintFinding] = field(default_factory=list)
    ok: bool = True
    summary: str = ""

    def to_dict(self) -> dict:
        return {
            "ok": self.ok,
            "summary": self.summary,
            "findings": [f.to_dict() for f in self.findings],
        }


@dataclass
class WikiCompileResult:
    pages_created: int = 0
    pages_updated: int = 0
    pages_unchanged: int = 0
    sources_processed: int = 0
    pages: list[WikiPage] = field(default_factory=list)
    sources: list[WikiSourceRecord] = field(default_factory=list)
