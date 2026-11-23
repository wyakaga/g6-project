"""Add the span mirror table used by the trace page.

Revision ID: 0003_spans
Revises: 0002_users
Create Date: 2026-11-23
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0003_spans"
down_revision: str | None = "0002_users"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the spans table and its run index."""
    op.execute(
        """CREATE TABLE IF NOT EXISTS spans (
            span_id TEXT PRIMARY KEY,
            trace_id TEXT NOT NULL,
            run_id TEXT,
            name TEXT NOT NULL,
            kind TEXT,
            started_at TEXT NOT NULL,
            ended_at TEXT NOT NULL,
            duration_ms REAL NOT NULL,
            status TEXT NOT NULL,
            attributes TEXT NOT NULL
        )"""
    )
    op.execute("CREATE INDEX IF NOT EXISTS idx_spans_run ON spans(run_id)")


def downgrade() -> None:
    """Drop the spans table."""
    op.execute("DROP TABLE IF EXISTS spans")
