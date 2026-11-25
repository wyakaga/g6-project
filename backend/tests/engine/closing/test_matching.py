from __future__ import annotations

from app.ledger.matching import (
    mark_internal_transfers,
    match_books_to_bank,
    match_evidences,
)


def bank(i, account, posted, direction, amount, description="Transfer"):
    return {
        "id": f"{account}:{i}",
        "account": account,
        "posted_at": posted,
        "direction": direction,
        "amount": amount,
        "description": description,
    }


def book(i, account, day, direction, amount, description="x", category=None):
    return {
        "id": f"b{account}:{i}",
        "doc_id": "d",
        "account": account,
        "date": day,
        "direction": direction,
        "amount": amount,
        "description": description,
        "category": category,
        "row": i,
    }


def codes(issues):
    return sorted(i["code"] for i in issues)


def test_exact_match_and_cash_only_account():
    lines = [bank(1, "BNI", "2026-01-02T10:00:00", "out", 500)]
    books = [
        book(1, "BNI", "2026-01-01", "out", 500, category="Bahan Baku"),
        book(2, "Kas Operasional", "2026-01-03", "out", 70, category="Biaya-Konsumsi"),
    ]
    transactions, issues = match_books_to_bank(lines, books)
    assert issues == []
    bni = next(t for t in transactions if t["account"] == "BNI")
    assert bni["book_entry_ids"] == ["bBNI:1"] and bni["book_category"] == "Bahan Baku"
    cash = next(t for t in transactions if t["account"] == "Kas Operasional")
    assert cash["bank_line_id"] is None and cash["book_category"] == "Biaya-Konsumsi"


def test_direction_amount_and_missing_findings():
    lines = [
        bank(1, "BNI", "2026-01-31T23:59:59", "out", 5_000, "Biaya Admin Rekening"),
        bank(2, "BNI", "2026-01-10T09:00:00", "out", 100_000),
        bank(3, "BNI", "2026-01-12T09:00:00", "in", 75_000),
    ]
    books = [
        book(1, "BNI", "2026-01-31", "in", 5_000, "Biaya - Admin Rekening"),
        book(2, "BNI", "2026-01-10", "out", 99_000),
        book(3, "BNI", "2026-01-20", "out", 1_234),
    ]
    _, issues = match_books_to_bank(lines, books)
    assert codes(issues) == [
        "amount_mismatch",
        "bank_without_book",
        "book_without_bank",
        "direction_mismatch",
    ]
    message = next(i["message"] for i in issues if i["code"] == "direction_mismatch")
    assert "balance off by 10,000" in message


def test_cash_report_category_is_not_trusted_when_direction_conflicts():
    lines = [bank(1, "BNI", "2026-01-02T10:00:00", "out", 500)]
    books = [
        book(
            1,
            "BNI",
            "2026-01-02",
            "out",
            500,
            category="Pendapatan Usaha (Penjualan Lainnya)",
        )
    ]
    transactions, _ = match_books_to_bank(lines, books)
    assert transactions[0]["book_category"] is None


def test_flip_and_bank_receipt_on_same_transfer_split_fee():
    lines = [
        bank(
            1,
            "BNI",
            "2026-01-01T16:28:32",
            "out",
            800_353,
            "Transfer BNI - PT FLIPTECH LENTERA",
        )
    ]
    transactions, _ = match_books_to_bank(lines, [])
    evidences = [
        {
            "id": "e1",
            "doc_id": "e1",
            "kind": "bukti_transfer",
            "channel": "BNI",
            "date": "2026-01-01T16:28:32",
            "amount": 800_353,
            "total": 800_353,
            "note": "Tepung beras",
            "payee": "FLIPTECH",
        },
        {
            "id": "e2",
            "doc_id": "e2",
            "kind": "bukti_transfer",
            "channel": "Flip",
            "date": "2026-01-01T16:29:21",
            "amount": 800_000,
            "total": 800_000,
            "note": "Tepung beras dan giling jagung",
            "payee": "Pak Falah",
        },
    ]
    transactions, issues = match_evidences(transactions, evidences)
    assert issues == []
    main, fee = transactions
    assert (main["amount"], fee["amount"], fee["kind"]) == (800_000, 353, "fee")
    assert main["evidence_ids"] == ["e1", "e2"]
    assert sum(t["amount"] for t in transactions) == 800_353


def test_unmatched_receipt_is_reported():
    transactions, _ = match_books_to_bank(
        [bank(1, "BNI", "2026-01-01T10:00:00", "out", 10)], []
    )
    _, issues = match_evidences(
        transactions,
        [
            {
                "id": "e",
                "doc_id": "e",
                "kind": "nota",
                "channel": None,
                "date": "2026-01-05",
                "amount": 999,
                "total": 999,
            }
        ],
    )
    assert codes(issues) == ["evidence_without_transaction"]


def test_internal_transfer_between_company_accounts():
    lines = [bank(1, "BNI", "2026-01-06T09:00:00", "out", 200_000)]
    books = [
        book(
            1,
            "Kas Operasional",
            "2026-01-06",
            "in",
            200_000,
            "Transfer dari BNI ke kas operasional",
        )
    ]
    transactions, _ = match_books_to_bank(lines, books)
    assert mark_internal_transfers(transactions) == 1
    assert {t["kind"] for t in transactions} == {"internal_transfer"}
