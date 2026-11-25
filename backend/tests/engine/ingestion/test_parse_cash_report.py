from __future__ import annotations

from datetime import datetime

import pytest

from app.ingestion.nodes.intake import normalize
from app.ingestion.nodes.parse_cash_report import cell_date, read_cash_report, to_int

from .conftest import write_cash_report


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (datetime(2026, 1, 7), "2026-01-07"),
        ("1 Juni 2026", "2026-06-01"),
        ("1-Maret -26", "2026-03-01"),
        ("9 -Maret -26", "2026-03-09"),
        ("3-Mart-26", "2026-03-03"),
        ("11-Mei-26", "2026-05-11"),
        ("SUB TOTAL", None),
        ("31-Feb-26", None),
        (None, None),
    ],
)
def test_cell_date(value, expected):
    assert cell_date(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (2180712.0, 2_180_712),
        ("Rp 1.234.567", 1_234_567),
        ("", None),
        ("abc", None),
    ],
)
def test_to_int(value, expected):
    assert to_int(value) == expected


@pytest.fixture
def cash_doc(tmp_path):
    path = write_cash_report(tmp_path / "Cash Report BRI-PT Contoh.xlsx")
    return normalize({"source": "upload", "path": str(path)})


def test_reads_copy_sheet_for_period(cash_doc):
    entries, summary, issues = read_cash_report(cash_doc, "2026-01")
    assert issues == []
    assert summary["sheet"].startswith("Salinan")
    assert summary["opening_balance"] == 5_000_000
    assert [e["date"] for e in entries] == ["2026-01-07", "2026-01-07", "2026-01-20"]
    assert [(e["direction"], e["amount"]) for e in entries] == [
        ("out", 500_000),
        ("out", 1_250_000),
        ("in", 10_000),
    ]
    assert entries[-1]["balance"] == 3_260_000
    assert len({e["id"] for e in entries}) == 3


def test_ids_differ_between_periods(cash_doc):
    january, _, _ = read_cash_report(cash_doc, "2026-01")
    february, summary, _ = read_cash_report(cash_doc, "2026-02")
    assert february == []
    assert summary["opening_balance"] == 3_260_000
    assert all(":2026-01:" in e["id"] for e in january)


def test_missing_period(cash_doc):
    entries, summary, issues = read_cash_report(cash_doc, "2026-09")
    assert entries == [] and summary is None
    assert [i["code"] for i in issues] == ["period_missing"]
