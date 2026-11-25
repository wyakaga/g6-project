from __future__ import annotations

from datetime import datetime

from app.ingestion.bni_statement import (
    parse_bni_statement,
    parse_summary,
    row_datetime,
    signed_amount,
)

from .conftest import bni_page


def test_signed_amount():
    assert signed_amount("-800,353") == -800_353
    assert signed_amount("+210,000") == 210_000
    assert signed_amount("−1,000") == -1_000
    assert signed_amount("Transfer") is None


def test_row_datetime():
    assert row_datetime("01 Jan 2026", "16:28:32 WIB") == datetime(
        2026, 1, 1, 16, 28, 32
    )
    assert row_datetime("05 Mei 2026", "") == datetime(2026, 5, 5)
    assert row_datetime("Saldo Awal", "") is None


def test_parse_summary():
    assert parse_summary(bni_page()) == {
        "period_start": "2026-01-01",
        "period_end": "2026-01-31",
        "opening_balance": 1_000_000,
        "total_in": 250_000,
        "total_out": 150_000,
        "closing_balance": 1_100_000,
    }


def test_rows_and_direction_from_balance_when_sign_missing():
    rows, summary, unreadable = parse_bni_statement([bni_page()])
    assert unreadable == []
    assert summary["closing_balance"] == 1_100_000
    assert [(r[2], r[3], r[4]) for r in rows] == [
        (100_000, 0, 900_000),
        (0, 250_000, 1_150_000),
        (50_000, 0, 1_100_000),
    ]
    assert rows[0][0] == datetime(2026, 1, 1, 10, 0, 0)
    assert rows[1][1] == "Transfer BCA - PELANGGAN DUA"


def test_unreadable_row_is_reported():
    page = bni_page(rows=[("01 Jan 2026", "10:00:00 WIB", "X", "???", "900,000")])
    rows, _, unreadable = parse_bni_statement([page])
    assert rows == []
    assert unreadable == ["01 Jan 2026"]
