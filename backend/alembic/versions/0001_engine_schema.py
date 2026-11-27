"""Create the close-the-books engine schema.

Revision ID: 0001_engine_schema
Revises:
Create Date: 2026-11-23
"""

from collections.abc import Sequence

from alembic import op
from app.ingestion.store import SCHEMA_POSTGRES
from app.ledger.repository import SCHEMA as REPOSITORY_SCHEMA

revision: str = "0001_engine_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _statements(script: str) -> list[str]:
    return [statement.strip() for statement in script.split(";") if statement.strip()]


def upgrade() -> None:
    """Create ingestion, closing, chat, and span tables."""
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    for statement in _statements(SCHEMA_POSTGRES):
        op.execute(statement)
    for statement in _statements(REPOSITORY_SCHEMA):
        op.execute(statement)


def downgrade() -> None:
    """Drop the engine tables."""
    tables = [
        "app_settings",
        "chat_messages",
        "chat_sessions",
        "review_items",
        "chat_entries",
        "category_rules",
        "ledger_entries",
        "closings",
        "ocr_cache",
        "issues",
        "policy_chunks",
        "policy_documents",
        "evidences",
        "book_summaries",
        "book_entries",
        "statement_summaries",
        "bank_lines",
        "documents",
        "runs",
        "llm_cache",
    ]
    for table in tables:
        op.execute(f"DROP TABLE IF EXISTS {table} CASCADE")
