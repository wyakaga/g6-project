from __future__ import annotations

import re
from datetime import datetime
from statistics import median

from .ocr import OcrPage, OcrWord

MONTHS = {
    "jan": 1,
    "feb": 2,
    "mar": 3,
    "apr": 4,
    "mei": 5,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "agu": 8,
    "agt": 8,
    "aug": 8,
    "sep": 9,
    "okt": 10,
    "oct": 10,
    "nov": 11,
    "des": 12,
    "dec": 12,
}
ROW_DATE_RE = re.compile(r"^(\d{1,2})\s+([A-Za-z]{3,})\s+(\d{4})$")
TIME_RE = re.compile(r"(\d{1,2})[:.](\d{2})[:.](\d{2})")
PERIOD_RE = re.compile(
    r"periode\s*:?\s*(\d{1,2})\s*-\s*(\d{1,2})\s+([a-z]+)\s+(\d{4})", re.IGNORECASE
)
MINUS_SIGNS = ("-", "−", "–")

DATE_COLUMN_END = 0.21
DESCRIPTION_COLUMN_END = 0.55
AMOUNT_COLUMN_END = 0.72
SUMMARY_LABELS = {
    "opening_balance": "saldo awal",
    "total_in": "total pemasukan",
    "total_out": "total pengeluaran",
    "closing_balance": "saldo akhir",
}

StatementRow = tuple[datetime, str, int, int, int | None]


def month_number(name: str) -> int | None:
    return MONTHS.get(name.lower()[:3])


def signed_amount(text: str) -> int | None:
    digits = re.sub(r"\D", "", text)
    if not digits:
        return None
    value = int(digits)
    return -value if text.lstrip().startswith(MINUS_SIGNS) else value


def normalized(text: str) -> str:
    return " ".join(text.lower().split())


def column(word: OcrWord, page: OcrPage) -> str:
    x = word.cx / page.width
    if x < DATE_COLUMN_END:
        return "date"
    if x < DESCRIPTION_COLUMN_END:
        return "description"
    if x < AMOUNT_COLUMN_END:
        return "amount"
    return "balance"


def row_datetime(date_text: str, time_text: str) -> datetime | None:
    match = ROW_DATE_RE.match(date_text.strip())
    if not match:
        return None
    month = month_number(match[2])
    if month is None:
        return None
    hour = minute = second = 0
    time_match = TIME_RE.search(time_text)
    if time_match:
        hour, minute, second = (int(part) for part in time_match.groups())
    return datetime(int(match[3]), month, int(match[1]), hour, minute, second)


def parse_summary(page: OcrPage) -> dict | None:
    values: dict[str, int] = {}
    for key, label in SUMMARY_LABELS.items():
        labels = [w for w in page.words if normalized(w.text) == label]
        if not labels:
            return None
        anchor = min(labels, key=lambda w: w.cy)
        below = [
            w
            for w in page.words
            if w.cy > anchor.cy
            and w.cy - anchor.cy < 4 * anchor.height
            and abs(w.cx - anchor.cx) < 0.1 * page.width
            and signed_amount(w.text) is not None
        ]
        if not below:
            return None
        values[key] = abs(signed_amount(min(below, key=lambda w: w.cy).text))

    period_start = period_end = None
    match = PERIOD_RE.search(" ".join(w.text for w in page.words))
    if match and month_number(match[3]):
        year, month = int(match[4]), month_number(match[3])
        period_start = f"{year}-{month:02d}-{int(match[1]):02d}"
        period_end = f"{year}-{month:02d}-{int(match[2]):02d}"

    return {"period_start": period_start, "period_end": period_end, **values}


def parse_rows(page: OcrPage) -> tuple[list[dict], list[str]]:
    anchors = sorted(
        (
            w
            for w in page.words
            if column(w, page) == "date" and ROW_DATE_RE.match(w.text.strip())
        ),
        key=lambda w: w.cy,
    )
    if not anchors:
        return [], []

    gaps = [b.cy - a.cy for a, b in zip(anchors, anchors[1:])]
    gap = median(gaps) if gaps else 4 * anchors[0].height

    rows: list[dict] = []
    unreadable: list[str] = []
    for i, anchor in enumerate(anchors):
        top = anchor.cy - anchor.height
        bottom = (
            anchors[i + 1].cy - anchor.height if i + 1 < len(anchors) else top + gap
        )
        cells: dict[str, list[OcrWord]] = {
            "date": [],
            "description": [],
            "amount": [],
            "balance": [],
        }
        for word in sorted(page.words, key=lambda w: (w.cy, w.x0)):
            if word is not anchor and top <= word.cy < bottom:
                cells[column(word, page)].append(word)

        posted = row_datetime(anchor.text, " ".join(w.text for w in cells["date"]))
        amounts = [signed_amount(w.text) for w in cells["amount"]]
        balances = [signed_amount(w.text) for w in cells["balance"]]
        amount = next((a for a in amounts if a is not None), None)
        balance = next((b for b in balances if b is not None), None)

        if posted is None or amount is None:
            unreadable.append(anchor.text)
            continue
        rows.append(
            {
                "posted_at": posted,
                "description": " ".join(w.text for w in cells["description"]),
                "amount": amount,
                "balance": abs(balance) if balance is not None else None,
            }
        )
    return rows, unreadable


def parse_bni_statement(
    pages: list[OcrPage],
) -> tuple[list[StatementRow], dict | None, list[str]]:
    summary = parse_summary(pages[0]) if pages else None

    raw_rows: list[dict] = []
    unreadable: list[str] = []
    for page in pages:
        page_rows, page_unreadable = parse_rows(page)
        raw_rows += page_rows
        unreadable += page_unreadable

    previous = summary["opening_balance"] if summary else None
    rows: list[StatementRow] = []
    for row in raw_rows:
        magnitude = abs(row["amount"])
        balance = row["balance"]
        if (
            previous is not None
            and balance is not None
            and abs(balance - previous) == magnitude
        ):
            is_out = balance < previous
        else:
            is_out = row["amount"] < 0
        rows.append(
            (
                row["posted_at"],
                row["description"],
                magnitude if is_out else 0,
                0 if is_out else magnitude,
                balance,
            )
        )
        if balance is not None:
            previous = balance
    return rows, summary, unreadable
