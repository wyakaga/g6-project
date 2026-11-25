from __future__ import annotations
import operator
from typing import Annotated, Literal, NotRequired, TypedDict

from app.domain import Direction, Document, Issue, Account, RawInput


class BankLine(TypedDict):
    id: str
    doc_id: str
    account: Account

    # includes time on receipt photos
    posted_at: str
    description: str
    direction: Direction
    amount: int
    balance: int | None


class StatementSummary(TypedDict):
    """Summary block at the end of a bank statement, as printed by the bank.
    Used to prove the parser didn't miss or invent any line."""

    doc_id: str
    account: Account
    period_start: str | None  # "2026-01-01"
    period_end: str | None  # "2026-01-31"
    opening_balance: int  # Saldo Awal
    total_out: int  # Total Transaksi Debet  (bank: debit = OUT)
    total_in: int  # Total Transaksi Kredit (bank: credit = IN)
    closing_balance: int  # Saldo Akhir


class BookEntry(TypedDict):
    id: str
    doc_id: str
    account: Account
    sheet: str
    row: int
    date: str | None
    description: str
    category: str | None
    counterparty: str | None
    direction: Direction
    amount: int
    balance: int | None


class BookSummary(TypedDict):
    doc_id: str
    account: Account
    sheet: str
    period: str
    opening_balance: int | None


class Evidence(TypedDict):
    id: str
    doc_id: str
    kind: Literal["bukti_transfer", "slip_gaji", "nota", "lainnya"]
    date: str | None
    amount: int | None
    fee: int | None
    total: int | None
    payer: str | None
    payee: str | None
    note: str | None
    channel: str | None
    account: Account | None


class PolicyDocument(TypedDict):
    doc_id: str
    title: str
    markdown: str
    images_found: int
    images_described: int


class PolicyChunk(TypedDict):
    id: str
    doc_id: str
    title: str
    section: str | None
    order: int
    text: str
    embedding: NotRequired[list[float] | None]
    embed_model: NotRequired[str | None]


class IngestState(TypedDict):
    run_id: str
    period: str
    inputs: list[RawInput]
    documents: NotRequired[list[Document]]
    bank_lines: NotRequired[list[BankLine]]
    statement_summaries: NotRequired[list[StatementSummary]]
    book_entries: NotRequired[list[BookEntry]]
    book_summaries: NotRequired[list[BookSummary]]
    evidences: NotRequired[list[Evidence]]
    policy_documents: NotRequired[list[PolicyDocument]]
    policy_chunks: NotRequired[list[PolicyChunk]]
    wiki_pages: NotRequired[list[dict]]
    wiki_sources: NotRequired[list[dict]]
    issues: NotRequired[Annotated[list[Issue], operator.add]]
