"""Add wiki pages and wiki sources tables for the policy knowledge wiki.

Revision ID: 0004_wiki
Revises: 0003_spans
Create Date: 2026-11-25
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0004_wiki"
down_revision: str | None = "0003_spans"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create wiki_pages and wiki_sources tables."""
    op.execute(
        """CREATE TABLE IF NOT EXISTS wiki_pages (
            slug TEXT PRIMARY KEY,
            kind TEXT NOT NULL CHECK (kind IN ('index', 'log', 'topic')),
            title TEXT NOT NULL,
            summary TEXT NOT NULL,
            markdown TEXT NOT NULL,
            source_doc_ids TEXT NOT NULL,
            outbound_links TEXT NOT NULL,
            tags TEXT NOT NULL,
            compiled_by TEXT NOT NULL,
            content_hash TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )"""
    )
    op.execute(
        """CREATE TABLE IF NOT EXISTS wiki_sources (
            doc_id TEXT PRIMARY KEY REFERENCES documents(id),
            title TEXT NOT NULL,
            markdown_hash TEXT NOT NULL,
            compiler_mode TEXT NOT NULL,
            topic_slugs TEXT NOT NULL,
            compiled_at TEXT NOT NULL
        )"""
    )
    op.execute("CREATE INDEX IF NOT EXISTS idx_wiki_pages_kind ON wiki_pages(kind)")


def downgrade() -> None:
    """Drop wiki tables."""
    op.execute("DROP TABLE IF EXISTS wiki_sources")
    op.execute("DROP TABLE IF EXISTS wiki_pages")
