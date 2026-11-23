from __future__ import annotations

import operator
from typing import Annotated, Literal, NotRequired, TypedDict

from app.domain import Account, Direction, Issue

Kind = Literal["regular", "internal_transfer", "fee"]
Source = Literal["rule", "cash_report", "llm", "jev", "pic", "fallback"]


class Transaction(TypedDict):
    id: str
    account: Account
    date: str
    posted_at: str | None
    direction: Direction
    amount: int
    description: str
    notes: list[str]
    bank_line_id: str | None
    book_entry_ids: list[str]
    evidence_ids: list[str]
    book_category: str | None
    kind: Kind
    category: str | None
    confidence: float | None
    category_source: Source | None
    reason: str | None


class LedgerEntry(TypedDict):
    id: str
    date: str
    account: Account
    direction: Direction
    amount: int
    category: str
    group: str
    description: str
    category_source: str
    confidence: float
    evidence_ids: list[str]
    bank_line_id: str | None


class Invariant(TypedDict):
    name: str
    passed: bool
    detail: str


class Verdict(TypedDict):
    passed: bool
    unsupported_numbers: list[str]
    attempts: int
    used_template: bool


class ClosingState(TypedDict):
    run_id: str
    period: str
    bank_lines: NotRequired[list[dict]]
    statement_summaries: NotRequired[list[dict]]
    book_entries: NotRequired[list[dict]]
    evidences: NotRequired[list[dict]]
    transactions: NotRequired[list[Transaction]]
    review_queue: NotRequired[list[str]]
    review_answers: NotRequired[dict[str, str]]
    ledger: NotRequired[list[LedgerEntry]]
    pnl: NotRequired[dict]
    invariants: NotRequired[list[Invariant]]
    report: NotRequired[str]
    verdict: NotRequired[Verdict]
    packet_path: NotRequired[str]
    issues: NotRequired[Annotated[list[Issue], operator.add]]
