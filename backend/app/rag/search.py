"""Vector similarity search over SOPs and company documentation."""

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession


async def search_documents(
    session: AsyncSession, query_embedding: list[float], limit: int = 5
) -> list[dict[str, Any]]:
    """Search document chunks using pgvector.

    The ledger itself is never embedded or searched here.

    Args:
        session: Active async database session.
        query_embedding: Dense vector for query.
        limit: Max retrieved chunks.

    Returns:
        List of matched document sections with citations.
    """
    return []
