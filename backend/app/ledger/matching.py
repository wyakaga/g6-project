from __future__ import annotations

from datetime import date, datetime

from app.ledger.categories import canonical, fits_direction
from app.domain import Issue

from app.closing.state import Transaction

DATE_TOLERANCE_DAYS = 3
AMOUNT_MISMATCH_RATIO = 0.10
MAX_FLIP_FEE = 10_000
TRANSFER_TOLERANCE_DAYS = 3


def day(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return (
            datetime.fromisoformat(value[:19]).date()
            if "T" in value
            else date.fromisoformat(value[:10])
        )
    except ValueError:
        return None


def days_apart(a: str | None, b: str | None) -> int | None:
    da, db = day(a), day(b)
    return None if da is None or db is None else abs((da - db).days)


def trusted_book_category(entry: dict) -> str | None:
    category = canonical(entry.get("category"))
    return (
        category if category and fits_direction(category, entry["direction"]) else None
    )


def from_bank_line(line: dict) -> Transaction:
    return Transaction(
        id=f"bank:{line['id']}",
        account=line["account"],
        date=line["posted_at"][:10],
        posted_at=line["posted_at"],
        direction=line["direction"],
        amount=line["amount"],
        description=line["description"],
        notes=[],
        bank_line_id=line["id"],
        book_entry_ids=[],
        evidence_ids=[],
        book_category=None,
        kind="regular",
        category=None,
        confidence=None,
        category_source=None,
        reason=None,
    )


def from_book_entry(entry: dict) -> Transaction:
    return Transaction(
        id=f"book:{entry['id']}",
        account=entry["account"],
        date=entry["date"] or "",
        posted_at=None,
        direction=entry["direction"],
        amount=entry["amount"],
        description=entry["description"],
        notes=[entry["description"]],
        bank_line_id=None,
        book_entry_ids=[entry["id"]],
        evidence_ids=[],
        book_category=trusted_book_category(entry),
        kind="regular",
        category=None,
        confidence=None,
        category_source=None,
        reason=None,
    )


def attach_book(transaction: Transaction, entry: dict) -> None:
    transaction["book_entry_ids"].append(entry["id"])
    transaction["notes"].append(entry["description"])
    if transaction["book_category"] is None:
        transaction["book_category"] = trusted_book_category(entry)


def match_books_to_bank(
    bank_lines: list[dict], book_entries: list[dict]
) -> tuple[list[Transaction], list[Issue]]:
    issues: list[Issue] = []
    transactions: list[Transaction] = []
    bank_accounts = {line["account"] for line in bank_lines}

    for account in sorted(
        {l["account"] for l in bank_lines} | {e["account"] for e in book_entries}
    ):
        lines = [from_bank_line(l) for l in bank_lines if l["account"] == account]
        entries = [e for e in book_entries if e["account"] == account]
        if account not in bank_accounts:
            transactions += [from_book_entry(e) for e in entries]
            continue

        unmatched: list[dict] = []
        for entry in entries:
            candidates = [
                t
                for t in lines
                if not t["book_entry_ids"]
                and t["direction"] == entry["direction"]
                and t["amount"] == entry["amount"]
                and (days_apart(t["date"], entry["date"]) or 0) <= DATE_TOLERANCE_DAYS
            ]
            if candidates:
                attach_book(
                    min(
                        candidates,
                        key=lambda t: days_apart(t["date"], entry["date"]) or 0,
                    ),
                    entry,
                )
            else:
                unmatched.append(entry)

        still_unmatched = []
        for entry in unmatched:
            flipped = [
                t
                for t in lines
                if not t["book_entry_ids"]
                and t["direction"] != entry["direction"]
                and t["amount"] == entry["amount"]
                and (days_apart(t["date"], entry["date"]) or 0) <= 1
            ]
            if not flipped:
                still_unmatched.append(entry)
                continue
            target = flipped[0]
            attach_book(target, entry)
            issues.append(
                Issue(
                    doc_id=entry["doc_id"],
                    code="direction_mismatch",
                    message=f"{account} cash report row {entry['row']} '{entry['description'][:40]}' "
                    f"{entry['amount']:,} recorded as {entry['direction']} but bank shows {target['direction']} "
                    f"on {target['date']} (balance off by {2 * entry['amount']:,})",
                )
            )
        unmatched = still_unmatched

        for entry in unmatched:
            near = [
                t
                for t in lines
                if not t["book_entry_ids"]
                and t["direction"] == entry["direction"]
                and abs(t["amount"] - entry["amount"])
                <= AMOUNT_MISMATCH_RATIO * max(t["amount"], 1)
                and (days_apart(t["date"], entry["date"]) or 0) <= 1
            ]
            if near:
                target = min(near, key=lambda t: abs(t["amount"] - entry["amount"]))
                attach_book(target, entry)
                issues.append(
                    Issue(
                        doc_id=entry["doc_id"],
                        code="amount_mismatch",
                        message=f"{account} cash report row {entry['row']} '{entry['description'][:40]}': "
                        f"{entry['amount']:,} vs bank {target['amount']:,} "
                        f"(diff {target['amount'] - entry['amount']:+,}) on {target['date']}",
                    )
                )
            else:
                issues.append(
                    Issue(
                        doc_id=entry["doc_id"],
                        code="book_without_bank",
                        message=f"{account} cash report row {entry['row']} {entry['date']} {entry['direction']} "
                        f"{entry['amount']:,} '{entry['description'][:40]}' has no bank line",
                    )
                )

        for t in lines:
            if not t["book_entry_ids"]:
                issues.append(
                    Issue(
                        doc_id=None,
                        code="bank_without_book",
                        message=f"{account} bank {t['date']} {t['direction']} {t['amount']:,} '{t['description'][:40]}' "
                        f"not in cash report",
                    )
                )
        transactions += lines
    return transactions, issues


def evidence_text(evidence: dict) -> str:
    parts = [evidence.get("note"), evidence.get("payee") and f"ke {evidence['payee']}"]
    return " ".join(p for p in parts if p)


def match_evidences(
    transactions: list[Transaction], evidences: list[dict]
) -> tuple[list[Transaction], list[Issue]]:
    issues: list[Issue] = []
    fees: list[Transaction] = []
    split: set[str] = set()
    ordered = sorted(evidences, key=lambda e: (e.get("channel") == "Flip", e["id"]))
    for evidence in ordered:
        amount = evidence.get("amount") or evidence.get("total")
        if not amount or not evidence.get("date"):
            continue
        candidates = [
            t
            for t in transactions
            if t["kind"] == "regular"
            and (days_apart(t["posted_at"] or t["date"], evidence.get("date")) or 0)
            <= 1
        ]
        if evidence.get("channel") == "Flip":
            exact = [
                t
                for t in candidates
                if t["direction"] == "out"
                and t["amount"] == amount
                and t["id"] not in split
                and "FLIP" in t["description"].upper()
            ]
            flip = [
                t
                for t in candidates
                if t["direction"] == "out"
                and "FLIP" in t["description"].upper()
                and t["id"] not in split
                and 0 < t["amount"] - amount <= MAX_FLIP_FEE
            ]
        else:
            exact = [
                t for t in candidates if t["amount"] == amount and not t["evidence_ids"]
            ]
            flip = []
        exact_time = [
            t
            for t in exact
            if t["posted_at"] and t["posted_at"][:16] == evidence["date"][:16]
        ]
        target = (exact_time or exact or [None])[0]
        if target is None and flip:
            target = min(
                flip,
                key=lambda t: (
                    t["amount"] - amount,
                    days_apart(t["posted_at"], evidence["date"]) or 0,
                ),
            )
            fee = target["amount"] - amount
            target["amount"] = amount
            split.add(target["id"])
            fees.append(
                Transaction(
                    id=f"{target['id']}:fee",
                    account=target["account"],
                    date=target["date"],
                    posted_at=target["posted_at"],
                    direction="out",
                    amount=fee,
                    description=f"Biaya admin Flip untuk {target['description']}",
                    notes=[],
                    bank_line_id=target["bank_line_id"],
                    book_entry_ids=[],
                    evidence_ids=[evidence["id"]],
                    book_category=None,
                    kind="fee",
                    category=None,
                    confidence=None,
                    category_source=None,
                    reason=None,
                )
            )
        if target is None:
            issues.append(
                Issue(
                    doc_id=evidence["doc_id"],
                    code="evidence_without_transaction",
                    message=f"{evidence.get('channel') or evidence['kind']} receipt {evidence.get('date')} "
                    f"{amount:,} '{(evidence.get('note') or '')[:40]}' matches no transaction",
                )
            )
            continue
        target["evidence_ids"].append(evidence["id"])
        text = evidence_text(evidence)
        if text:
            target["notes"].append(text)
    return transactions + fees, issues


def mark_internal_transfers(transactions: list[Transaction]) -> int:
    outgoing = [
        t for t in transactions if t["direction"] == "out" and t["kind"] == "regular"
    ]
    incoming = [
        t for t in transactions if t["direction"] == "in" and t["kind"] == "regular"
    ]
    paired = 0
    for out in outgoing:
        for inc in incoming:
            if (
                inc["kind"] != "regular"
                or inc["account"] == out["account"]
                or inc["amount"] != out["amount"]
            ):
                continue
            gap = days_apart(inc["date"], out["date"])
            if gap is None or gap > TRANSFER_TOLERANCE_DAYS:
                continue
            out["kind"] = inc["kind"] = "internal_transfer"
            out["reason"] = f"pair of {inc['id']}"
            inc["reason"] = f"pair of {out['id']}"
            paired += 1
            break
    return paired
