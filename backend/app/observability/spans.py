"""OpenTelemetry GenAI span writer to internal PostgreSQL spans table."""

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.ledger.models import AuditSpan


async def record_audit_span(
    session: AsyncSession,
    trace_id: str,
    span_id: str,
    name: str,
    attributes: dict[str, Any],
) -> AuditSpan:
    """Record span obeying OpenTelemetry GenAI semantic conventions.

    Args:
        session: Database session.
        trace_id: OpenTelemetry trace ID.
        span_id: OpenTelemetry span ID.
        name: Name of the executed operation.
        attributes: Dictionary of span attributes.

    Returns:
        Saved AuditSpan entity.
    """
    span = AuditSpan(
        trace_id=trace_id,
        span_id=span_id,
        name=name,
        attributes=attributes,
    )
    session.add(span)
    await session.flush()
    return span
