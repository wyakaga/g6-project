from __future__ import annotations
from collections.abc import Iterator
from datetime import datetime
from langgraph.runtime import Runtime
from app.domain import Issue
from ..bni_statement import parse_bni_statement
from ..context import IngestContext
from ..generic_statement import parse_generic_statement
from ..ocr import group_lines, read_all, render_pdf_pages
from ..state import BankLine, IngestState, StatementSummary
import re
import pymupdf


DATE_RE = re.compile(r"^\d{2}/\d{2}/\d{2} \d{2}:\d{2}:\d{2}$")
MONEY_RE = re.compile(r"^[\d,]+\.\d{2}$")


def to_rupiah(s: str) -> int:
    return int(s.replace(",", "").split(".")[0])


def parse_bri_text(text: str) -> Iterator[tuple[datetime, str, int, int, int]]:
    lines = [l.strip() for l in text.splitlines()]
    i = 0
    while i < len(lines):
        if not DATE_RE.match(lines[i]):
            i += 1
            continue

        posted = datetime.strptime(lines[i], "%d/%m/%y %H:%M:%S")
        j, desc, money = i + 1, [], []
        while j < len(lines) and len(money) < 3 and not DATE_RE.match(lines[j]):
            if MONEY_RE.match(lines[j]):
                money.append(to_rupiah(lines[j]))
            elif lines[j] and not money:
                desc.append(lines[j])
            j += 1

        if len(money) == 3:
            if desc and desc[-1].isdigit():  # last line before amounts = teller id
                desc = desc[:-1]
            yield posted, " ".join(desc), money[0], money[1], money[2]
        i = j


PERIOD_RE = re.compile(
    r"^(\d{2}/\d{2}/\d{2})\s*-\s*(\d{2}/\d{2}/\d{2})$"
)  # 01/01/26 - 31/01/26


def to_iso_date(s: str) -> str:
    """'31/01/26' -> '2026-01-31'"""
    return datetime.strptime(s, "%d/%m/%y").date().isoformat()


def parse_bri_summary(text: str) -> dict | None:
    """Read the summary block at the end of a BRI statement:

    Saldo Awal / Opening Balance
    Total Transaksi Debet / Total Debit Transaction
    Total Transaksi Kredit / Total Credit Transaction
    Saldo Akhir / Closing Balance      <- labels first,
    214,531,779.00                     <- then the 4 values in the same order
    22,066,136.00
    178,309.00
    192,643,952.00
    ...
    Periode Transaksi / Transaction Period
    :
    01/01/26 - 31/01/26
    """
    lines = [l.strip() for l in text.splitlines()]
    if "Closing Balance" not in lines:
        return None
    k = lines.index("Closing Balance")
    money = [to_rupiah(l) for l in lines[k + 1 : k + 10] if MONEY_RE.match(l)][:4]
    if len(money) != 4:
        return None

    period_start = period_end = None
    for l in lines:
        m = PERIOD_RE.match(l)
        if m:
            period_start, period_end = to_iso_date(m[1]), to_iso_date(m[2])
            break

    opening, total_out, total_in, closing = money
    return {
        "period_start": period_start,
        "period_end": period_end,
        "opening_balance": opening,
        "total_out": total_out,
        "total_in": total_in,
        "closing_balance": closing,
    }


def check_against_summary(lines: list[BankLine], s: StatementSummary) -> list[Issue]:
    """Did we read every line? Compare our sums with the bank's own totals."""
    out = sum(l["amount"] for l in lines if l["direction"] == "out")
    in_ = sum(l["amount"] for l in lines if l["direction"] == "in")
    checks = [
        ("total out", out, s["total_out"]),
        ("total in", in_, s["total_in"]),
        ("closing balance", s["opening_balance"] - out + in_, s["closing_balance"]),
    ]
    return [
        Issue(
            doc_id=s["doc_id"],
            code="statement_totals_mismatch",
            message=f"{s['account']} {name}: parsed {got:,}, statement says {want:,}",
        )
        for name, got, want in checks
        if got != want
    ]


def parse_mutation(state: IngestState, runtime: Runtime[IngestContext]) -> dict:
    px = runtime.context.px
    ocr = runtime.context.ocr
    docs = [d for d in state["documents"] if d["doc_type"] == "mutasi"]
    bank_lines: list[BankLine] = []
    summaries: list[StatementSummary] = []
    issues: list[Issue] = []

    with px.tool("parse_mutation", n_docs=len(docs)) as span:
        for d in docs:
            with pymupdf.open(d["path"]) as pdf:
                text = "\n".join(page.get_text() for page in pdf)

            unreadable: list[str] = []
            if text.strip():
                rows = list(parse_bri_text(text))
                raw = parse_bri_summary(text) if rows else None
                if not rows:
                    rows, raw, unreadable = parse_generic_statement(text.splitlines())
            elif ocr is None:
                issues.append(
                    Issue(
                        doc_id=d["id"],
                        code="scanned_pdf",
                        message=f"{d['account']} statement is a scan and no OCR engine is configured",
                    )
                )
                continue
            else:
                try:
                    with px.tool("ocr_statement", doc_id=d["id"]):
                        pages = read_all(ocr, render_pdf_pages(d["path"]))
                        failed = next(
                            (page for page in pages if isinstance(page, Exception)),
                            None,
                        )
                        if failed is not None:
                            raise failed
                except Exception as error:
                    issues.append(
                        Issue(
                            doc_id=d["id"],
                            code="ocr_failed",
                            message=f"{d['account']} statement: {type(error).__name__}: {error}",
                        )
                    )
                    continue
                rows, raw, unreadable = (
                    parse_bni_statement(pages)
                    if d["account"] == "BNI"
                    else ([], None, [])
                )
                if not rows:
                    lines = [line for page in pages for line in group_lines(page)]
                    rows, raw, unreadable = parse_generic_statement(lines)

            issues += [
                Issue(
                    doc_id=d["id"],
                    code="statement_row_unreadable",
                    message=f"{d['account']} statement row '{row}' could not be read",
                )
                for row in unreadable
            ]

            doc_lines: list[BankLine] = []
            for posted, desc, debit, credit, balance in rows:
                if debit == 0 and credit == 0:
                    continue
                doc_lines.append(
                    BankLine(
                        id=f"{d['id']}:{len(doc_lines) + 1}",
                        doc_id=d["id"],
                        account=d["account"],
                        posted_at=posted.isoformat(),
                        description=desc,
                        direction="out" if debit else "in",
                        amount=debit or credit,
                        balance=balance,
                    )
                )

            if not doc_lines:
                issues.append(
                    Issue(
                        doc_id=d["id"],
                        code="unknown_format",
                        message=f"no transactions found in {d['account']} statement",
                    )
                )
                continue
            bank_lines += doc_lines

            if raw is None:
                issues.append(
                    Issue(
                        doc_id=d["id"],
                        code="summary_missing",
                        message=f"{d['account']} statement: summary block not found, totals not verified",
                    )
                )
                continue
            summary = StatementSummary(doc_id=d["id"], account=d["account"], **raw)
            summaries.append(summary)
            issues += check_against_summary(doc_lines, summary)

        span.set_attribute("ctb.n_lines", len(bank_lines))
        span.set_attribute("ctb.n_summaries", len(summaries))
        span.set_attribute("ctb.n_issues", len(issues))

    return {
        "bank_lines": bank_lines,
        "statement_summaries": summaries,
        "issues": issues,
    }
