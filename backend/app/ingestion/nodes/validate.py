from __future__ import annotations

from collections import defaultdict

from langgraph.runtime import Runtime

from app.domain import Issue

from ..context import IngestContext
from ..state import BankLine, BookEntry, IngestState


def locate(row: BankLine | BookEntry) -> str:
    if "row" in row:
        return f"{row['account']} cash report {row['sheet']} row {row['row']}"
    return f"{row['account']} statement {row['posted_at']}"


def balance_issues(
    rows: list[BankLine] | list[BookEntry], opening: int | None
) -> list[Issue]:
    issues: list[Issue] = []
    previous = opening
    for row in rows:
        sign = 1 if row["direction"] == "in" else -1
        expected = None if previous is None else previous + sign * row["amount"]
        actual = row["balance"]
        if expected is not None and actual is not None and expected != actual:
            issues.append(
                Issue(
                    doc_id=row["doc_id"],
                    code="balance_break",
                    message=f"{locate(row)}: expected {expected:,}, found {actual:,} "
                    f"(diff {actual - expected:+,})",
                )
            )
        previous = actual if actual is not None else expected
    return issues


def group_by_doc(rows: list) -> dict[str, list]:
    groups: dict[str, list] = defaultdict(list)
    for row in rows:
        groups[row["doc_id"]].append(row)
    return groups


def check_bank_balances(state: IngestState) -> list[Issue]:
    openings = {
        s["doc_id"]: s["opening_balance"] for s in state.get("statement_summaries", [])
    }
    issues: list[Issue] = []
    for doc_id, rows in group_by_doc(state.get("bank_lines", [])).items():
        issues += balance_issues(rows, openings.get(doc_id))
    return issues


def check_book_balances(state: IngestState) -> list[Issue]:
    openings = {
        s["doc_id"]: s["opening_balance"] for s in state.get("book_summaries", [])
    }
    issues: list[Issue] = []
    for doc_id, rows in group_by_doc(state.get("book_entries", [])).items():
        issues += balance_issues(rows, openings.get(doc_id))
    return issues


def check_openings(state: IngestState) -> list[Issue]:
    openings: dict[str, int] = defaultdict(int)
    counts: dict[str, int] = defaultdict(int)
    for s in state.get("statement_summaries", []):
        openings[s["account"]] += s["opening_balance"]
        counts[s["account"]] += 1
    issues: list[Issue] = []
    for book in state.get("book_summaries", []):
        if book["opening_balance"] is None:
            issues.append(
                Issue(
                    doc_id=book["doc_id"],
                    code="opening_balance_missing",
                    message=f"{book['account']} cash report {book['sheet']} has no opening balance",
                )
            )
            continue
        account = book["account"]
        if account in openings and openings[account] != book["opening_balance"]:
            source = (
                "bank statement"
                if counts[account] == 1
                else f"{counts[account]} bank statements combined"
            )
            issues.append(
                Issue(
                    doc_id=book["doc_id"],
                    code="opening_balance_mismatch",
                    message=f"{account} opening: cash report {book['opening_balance']:,}, "
                    f"{source} {openings[account]:,}",
                )
            )
    return issues


def check_periods(state: IngestState) -> list[Issue]:
    period = state["period"]
    issues: list[Issue] = []

    for s in state.get("statement_summaries", []):
        bounds = [s["period_start"], s["period_end"]]
        if any(b is None or b[:7] != period for b in bounds):
            issues.append(
                Issue(
                    doc_id=s["doc_id"],
                    code="statement_period_mismatch",
                    message=f"{s['account']} statement covers {s['period_start']}..{s['period_end']}, "
                    f"closing period is {period}",
                )
            )

    for line in state.get("bank_lines", []):
        if line["posted_at"][:7] != period:
            issues.append(
                Issue(
                    doc_id=line["doc_id"],
                    code="out_of_period",
                    message=f"{locate(line)} is outside {period}",
                )
            )

    for entry in state.get("book_entries", []):
        if entry["date"] is None:
            issues.append(
                Issue(
                    doc_id=entry["doc_id"],
                    code="missing_date",
                    message=f"{locate(entry)} has no transaction date",
                )
            )
        elif entry["date"][:7] != period:
            issues.append(
                Issue(
                    doc_id=entry["doc_id"],
                    code="out_of_period",
                    message=f"{locate(entry)} dated {entry['date']} is outside {period}",
                )
            )

    return issues


def check_evidences(state: IngestState) -> list[Issue]:
    period = state["period"]
    issues: list[Issue] = []
    for evidence in state.get("evidences", []):
        if evidence["date"] and evidence["date"][:7] != period:
            issues.append(
                Issue(
                    doc_id=evidence["doc_id"],
                    code="out_of_period",
                    message=f"{evidence['kind']} {evidence['doc_id']} dated {evidence['date']} is outside {period}",
                )
            )
        if evidence["amount"] is None and evidence["total"] is None:
            issues.append(
                Issue(
                    doc_id=evidence["doc_id"],
                    code="receipt_amount_missing",
                    message=f"{evidence['kind']} {evidence['doc_id']}: no amount could be read, needs review",
                )
            )
        parts = (evidence["amount"], evidence["fee"], evidence["total"])
        if (
            None not in parts
            and evidence["amount"] + evidence["fee"] != evidence["total"]
        ):
            issues.append(
                Issue(
                    doc_id=evidence["doc_id"],
                    code="receipt_total_mismatch",
                    message=f"{evidence['doc_id']}: {evidence['amount']:,} + {evidence['fee']:,} "
                    f"!= {evidence['total']:,}",
                )
            )
    return issues


BANK_ACCOUNTS = {"BRI", "BNI", "Bank Jago", "Bank Nusantara", "Bank Swadaya"}


def check_statement_coverage(state: IngestState) -> list[Issue]:
    covered = {s["account"] for s in state.get("statement_summaries", [])}
    covered |= {line["account"] for line in state.get("bank_lines", [])}
    usage: dict[str, int] = defaultdict(int)
    for entry in state.get("book_entries", []):
        usage[entry["account"]] += 1
    for evidence in state.get("evidences", []):
        if evidence.get("account"):
            usage[evidence["account"]] += 1
    return [
        Issue(
            doc_id=None,
            code="statement_missing",
            message=f"{account}: {count} cash report rows/receipts but no bank statement "
            f"for {state['period']}, cannot reconcile",
        )
        for account, count in sorted(usage.items())
        if account in BANK_ACCOUNTS and account not in covered
    ]


def validate(state: IngestState, runtime: Runtime[IngestContext]) -> dict:
    px = runtime.context.px
    with px.gate("validate", passed=True) as span:
        issues = [
            *check_bank_balances(state),
            *check_book_balances(state),
            *check_openings(state),
            *check_periods(state),
            *check_evidences(state),
            *check_statement_coverage(state),
        ]
        span.set_attribute("ctb.passed", not issues)
        span.set_attribute("ctb.n_issues", len(issues))
    return {"issues": issues}
