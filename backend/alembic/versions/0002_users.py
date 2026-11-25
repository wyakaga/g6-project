"""Add user accounts for reviewer and data-steward sessions.

Revision ID: 0002_users
Revises: 0001_engine_schema
Create Date: 2026-11-23
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0002_users"
down_revision: str | None = "0001_engine_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the users table."""
    op.execute(
        """CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK (
                role IN ('reviewer', 'data_steward', 'data_manager')
            ),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )"""
    )


def downgrade() -> None:
    """Drop the users table."""
    op.execute("DROP TABLE IF EXISTS users")
