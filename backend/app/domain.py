from __future__ import annotations
from typing import Literal, NotRequired, TypedDict

Account = Literal[
    "BRI", "BNI", "Bank Jago", "Kas Operasional", "Bank Nusantara", "Bank Swadaya"
]

Direction = Literal["in", "out"]
DocType = Literal["bukti", "mutasi", "cash_report", "policy"]
Source = Literal["upload", "telegram", "chat"]


class RawInput(TypedDict):
    source: Source
    path: NotRequired[str]
    text: NotRequired[str]


class Document(TypedDict):
    id: str
    hash: str
    mime: str
    doc_type: DocType
    account: Account | None
    source: Source
    received_at: str
    path: str | None
    text: str | None


class Issue(TypedDict):
    doc_id: str | None
    code: str
    message: str
