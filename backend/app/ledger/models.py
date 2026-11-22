"""SQLAlchemy ORM models for transactions, reconciliation, review queue, and spans."""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """Base declarative model class."""


class Transaction(Base):
    """Ledger transaction record adhering to SOP inversion rules.

    DEBET: Cash in.
    KREDIT: Cash out.
    """

    __tablename__ = "transactions"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    account: Mapped[str] = mapped_column(String(50), index=True)
    transaction_date: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), index=True
    )
    input_date: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    admin_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    description: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(100), index=True)
    notes_in: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes_out: Mapped[str | None] = mapped_column(Text, nullable=True)
    debet: Mapped[Decimal] = mapped_column(Numeric(15, 2), default=Decimal("0.00"))
    kredit: Mapped[Decimal] = mapped_column(Numeric(15, 2), default=Decimal("0.00"))
    saldo: Mapped[Decimal] = mapped_column(Numeric(15, 2), default=Decimal("0.00"))
    receipt_attachment: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_pnl_item: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    is_internal_transfer: Mapped[bool] = mapped_column(
        Boolean, default=False, index=True
    )
    source_file: Mapped[str | None] = mapped_column(String(255), nullable=True)
    source_row_index: Mapped[int | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )


class ReconciliationRun(Base):
    """Reconciliation run history and audit log."""

    __tablename__ = "reconciliation_runs"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    period: Mapped[str] = mapped_column(String(7), index=True)
    account: Mapped[str] = mapped_column(String(50), index=True)
    status: Mapped[str] = mapped_column(String(30), default="PENDING")
    matched_count: Mapped[int] = mapped_column(default=0)
    selisih_count: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )


class PicReviewItem(Base):
    """Items routed to PIC human review queue."""

    __tablename__ = "pic_review_items"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    transaction_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("transactions.id"), nullable=True
    )
    reason: Mapped[str] = mapped_column(String(100))
    confidence_score: Mapped[float | None] = mapped_column(nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="PENDING", index=True)
    resolution: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )


class DocumentChunk(Base):
    """Document text chunks for SOP vector search."""

    __tablename__ = "document_chunks"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    document_title: Mapped[str] = mapped_column(String(255))
    content: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(1024), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )


class AuditSpan(Base):
    """OpenTelemetry GenAI span record for self-hosted observability."""

    __tablename__ = "audit_spans"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    trace_id: Mapped[str] = mapped_column(String(64), index=True)
    span_id: Mapped[str] = mapped_column(String(64), index=True)
    name: Mapped[str] = mapped_column(String(100))
    attributes: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
