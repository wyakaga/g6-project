from __future__ import annotations

import re
from datetime import date, datetime

from langgraph.runtime import Runtime
from openpyxl import load_workbook

from app.domain import Document, Issue

from ..context import IngestContext
from ..state import BookEntry, BookSummary, IngestState

MONTHS = {
    "januari": 1,
    "februari": 2,
    "maret": 3,
    "april": 4,
    "mei": 5,
    "juni": 6,
    "juli": 7,
    "agustus": 8,
    "september": 9,
    "oktober": 10,
    "november": 11,
    "desember": 12,
}


TEXT_DATE_RE = re.compile(
    r"^\s*(\d{1,2})\s*[-\s]\s*([A-Za-z]+)\s*[-\s]\s*(\d{4}|\d{2})\s*$"
)
FOOTER_MARKERS = ("sub total", "sisa saldo", "grand total", "disetujui")


def cell_date(value) -> str | None:
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    try:
        return date.fromisoformat(cleaned).isoformat()
    except ValueError:
        pass
    match = TEXT_DATE_RE.match(cleaned)
    if not match:
        return None
    month = next(
        (number for name, number in MONTHS.items() if name[:3] == match[2].lower()[:3]),
        None,
    )
    if month is None:
        return None
    year = int(match[3])
    year = year + 2000 if year < 100 else year
    try:
        return date(year, month, int(match[1])).isoformat()
    except ValueError:
        return None


def is_footer(value) -> bool:
    return isinstance(value, str) and value.strip().lower().startswith(FOOTER_MARKERS)


def sheet_period(ws) -> str | None:
    """Find 'Periode Januari 2026' in the top rows -> '2026-01'.
    Sheet names are truncated (e.g. 'Salinan dari Cash Report BNI-Ja'), so we
    read the period from inside the sheet instead of its name."""
    for row in ws.iter_rows(min_row=1, max_row=5, max_col=3, values_only=True):
        for v in row:
            if isinstance(v, str) and v.strip().lower().startswith("periode"):
                parts = v.lower().split()
                if len(parts) >= 3 and parts[1] in MONTHS:
                    return f"{parts[2]}-{MONTHS[parts[1]]:02d}"
    return None


def pick_sheet(wb, period: str):
    """Prefer 'Salinan dari ...' (Q&A #2), otherwise any sheet for the period."""
    matches = [ws for ws in wb.worksheets if sheet_period(ws) == period]
    copies = [ws for ws in matches if ws.title.lower().startswith("salinan")]
    return (copies or matches or [None])[0]


def to_int(v) -> int | None:
    """Excel cell -> rupiah int. Handles numbers and 'Rp 1.234' strings."""
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return int(round(v))
    s = str(v).replace("Rp", "").replace(".", "").replace(",", "").strip()
    return int(s) if s.lstrip("-").isdigit() else None


def clean(v) -> str | None:
    """Collapse whitespace/newlines; empty -> None."""
    return " ".join(str(v).split()) if v not in (None, "") else None


def read_cash_report(
    d: Document, period: str
) -> tuple[list[BookEntry], BookSummary | None, list[Issue]]:
    entries: list[BookEntry] = []
    issues: list[Issue] = []

    wb = load_workbook(d["path"], read_only=True, data_only=True)
    try:
        ws = pick_sheet(wb, period)
        if ws is None:
            issues.append(
                Issue(
                    doc_id=d["id"],
                    code="period_missing",
                    message=f"{d['account']} cash report has no sheet for {period}",
                )
            )
            return entries, None, issues

        header_seen = False
        last_date: str | None = None
        opening_balance: int | None = None
        for r, row in enumerate(ws.iter_rows(max_col=10, values_only=True), start=1):
            if not header_seen:
                header_seen = row[2] == "KETERANGAN"
                continue

            if any(is_footer(cell) for cell in row[:3]):
                break

            _, tx_date, desc, category, note_in, note_out, debit, credit, balance, _ = (
                row
            )

            parsed_date = cell_date(tx_date)
            if parsed_date is not None:
                last_date = parsed_date
            elif tx_date not in (None, ""):
                issues.append(
                    Issue(
                        doc_id=d["id"],
                        code="unparsed_date",
                        message=f"{ws.title} row {r}: date {tx_date!r} not understood",
                    )
                )

            description = clean(desc)
            if description is None:
                continue
            if description.lower().startswith("saldo awal"):
                opening_balance = to_int(balance)
                if opening_balance is None:
                    opening_balance = to_int(debit) or to_int(credit)
                continue

            amount_in, amount_out = (
                to_int(debit),
                to_int(credit),
            )  # Cash Report: DEBET = IN
            if not amount_in and not amount_out:
                issues.append(
                    Issue(
                        doc_id=d["id"],
                        code="row_without_amount",
                        message=f"{ws.title} row {r}: '{description[:40]}' has no amount",
                    )
                )
                continue

            entries.append(
                BookEntry(
                    id=f"{d['id']}:{period}:{r}",
                    doc_id=d["id"],
                    account=d["account"],
                    sheet=ws.title,
                    row=r,
                    date=last_date,
                    description=description,
                    category=clean(category),
                    counterparty=clean(note_in if amount_in else note_out),
                    direction="in" if amount_in else "out",
                    amount=amount_in or amount_out,
                    balance=to_int(balance),
                )
            )
        summary = BookSummary(
            doc_id=d["id"],
            account=d["account"],
            sheet=ws.title,
            period=period,
            opening_balance=opening_balance,
        )
    finally:
        wb.close()

    return entries, summary, issues


def parse_cash_report(state: IngestState, runtime: Runtime[IngestContext]) -> dict:
    px = runtime.context.px
    docs = [d for d in state["documents"] if d["doc_type"] == "cash_report"]
    entries: list[BookEntry] = []
    summaries: list[BookSummary] = []
    issues: list[Issue] = []

    with px.tool("parse_cash_report", n_docs=len(docs)) as span:
        for d in docs:
            doc_entries, summary, doc_issues = read_cash_report(d, state["period"])
            entries += doc_entries
            issues += doc_issues
            if summary is not None:
                summaries.append(summary)

        span.set_attribute("ctb.n_entries", len(entries))
        span.set_attribute("ctb.n_summaries", len(summaries))
        span.set_attribute("ctb.n_issues", len(issues))

    return {"book_entries": entries, "book_summaries": summaries, "issues": issues}
