from __future__ import annotations

from app.ingestion.nodes.validate import (
    balance_issues,
    check_evidences,
    check_openings,
    check_periods,
    check_statement_coverage,
)


def bank_line(i, direction, amount, balance, posted="2026-01-05T10:00:00"):
    return {
        "id": f"s:{i}",
        "doc_id": "s",
        "account": "BRI",
        "posted_at": posted,
        "description": "x",
        "direction": direction,
        "amount": amount,
        "balance": balance,
    }


def test_balance_issues_flags_single_break_and_resyncs():
    rows = [
        bank_line(1, "out", 100, 900),
        bank_line(2, "out", 100, 790),
        bank_line(3, "in", 10, 800),
    ]
    issues = balance_issues(rows, 1_000)
    assert len(issues) == 1
    assert "expected 800, found 790" in issues[0]["message"]


def test_balance_issues_carries_missing_balance():
    rows = [bank_line(1, "out", 100, None), bank_line(2, "out", 100, 800)]
    assert balance_issues(rows, 1_000) == []


def test_check_openings():
    state = {
        "statement_summaries": [
            {"doc_id": "s", "account": "BRI", "opening_balance": 1_000}
        ],
        "book_summaries": [
            {
                "doc_id": "b",
                "account": "BRI",
                "sheet": "X",
                "period": "2026-01",
                "opening_balance": 900,
            },
            {
                "doc_id": "c",
                "account": "BNI",
                "sheet": "Y",
                "period": "2026-01",
                "opening_balance": None,
            },
        ],
    }
    assert sorted(i["code"] for i in check_openings(state)) == [
        "opening_balance_mismatch",
        "opening_balance_missing",
    ]


def test_check_openings_sums_multiple_statements_per_account():
    pockets = [
        {"doc_id": "p1", "account": "Bank Jago", "opening_balance": 600},
        {"doc_id": "p2", "account": "Bank Jago", "opening_balance": 400},
    ]
    book = {"doc_id": "b", "account": "Bank Jago", "sheet": "X", "period": "2026-01"}
    assert (
        check_openings(
            {
                "statement_summaries": pockets,
                "book_summaries": [{**book, "opening_balance": 1_000}],
            }
        )
        == []
    )
    issues = check_openings(
        {
            "statement_summaries": pockets,
            "book_summaries": [{**book, "opening_balance": 900}],
        }
    )
    assert [i["code"] for i in issues] == ["opening_balance_mismatch"]
    assert "2 bank statements combined 1,000" in issues[0]["message"]


def test_check_periods():
    state = {
        "period": "2026-01",
        "statement_summaries": [
            {
                "doc_id": "s",
                "account": "BRI",
                "period_start": "2026-02-01",
                "period_end": "2026-02-28",
            }
        ],
        "bank_lines": [bank_line(1, "out", 1, 1, posted="2026-02-03T10:00:00")],
        "book_entries": [
            {
                "id": "b:1",
                "doc_id": "b",
                "account": "BRI",
                "sheet": "X",
                "row": 7,
                "date": None,
            },
            {
                "id": "b:2",
                "doc_id": "b",
                "account": "BRI",
                "sheet": "X",
                "row": 8,
                "date": "1933-01-26",
            },
        ],
    }
    codes = sorted(i["code"] for i in check_periods(state))
    assert codes == [
        "missing_date",
        "out_of_period",
        "out_of_period",
        "statement_period_mismatch",
    ]


def test_check_evidences():
    base = {"doc_id": "e", "kind": "bukti_transfer", "fee": None}
    state = {
        "period": "2026-01",
        "evidences": [
            {**base, "date": "2026-01-02", "amount": 100, "fee": 5, "total": 105},
            {**base, "date": "2026-01-02", "amount": 100, "fee": 5, "total": 110},
            {**base, "date": "2025-12", "amount": 100, "total": 100},
        ],
    }
    assert sorted(i["code"] for i in check_evidences(state)) == [
        "out_of_period",
        "receipt_total_mismatch",
    ]


def test_receipt_without_amount_goes_to_review():
    state = {
        "period": "2026-01",
        "evidences": [
            {
                "doc_id": "e",
                "kind": "lainnya",
                "date": None,
                "amount": None,
                "fee": None,
                "total": None,
            },
        ],
    }
    assert [i["code"] for i in check_evidences(state)] == ["receipt_amount_missing"]


def test_statement_coverage():
    state = {
        "period": "2026-01",
        "statement_summaries": [{"account": "BRI"}],
        "bank_lines": [{"account": "BNI"}],
        "book_entries": [
            {"account": "BRI"},
            {"account": "Kas Operasional"},
            {"account": "BNI"},
        ],
        "evidences": [
            {"account": "Bank Jago"},
            {"account": "Bank Jago"},
            {"account": None},
        ],
    }
    issues = check_statement_coverage(state)
    assert [i["code"] for i in issues] == ["statement_missing"]
    assert issues[0]["message"].startswith("Bank Jago: 2 ")
