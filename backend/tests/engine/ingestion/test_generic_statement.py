from __future__ import annotations

from datetime import datetime

from app.ingestion.generic_statement import money_tokens, parse_generic_statement
from app.ingestion.nodes.intake import normalize
from app.ingestion.nodes.parse_mutation import parse_mutation
from app.ingestion.nodes.validate import check_bank_balances, check_statement_coverage

from .conftest import runtime_for, text_page, write_scanned_pdf, write_text_pdf

SIGNED_WITH_SUMMARY = [
    "Bank Contoh",
    "Mutasi Rekening",
    "Periode 01/01/2026 - 31/01/2026",
    "Saldo Awal Rp1.000.000",
    "01 Jan 2026 10:15 Transfer ke SITI AMINAH -Rp100.000 Rp900.000",
    "02 Jan 2026 08:00 Terima dari BUDI +Rp250.000 Rp1.150.000",
    "03 Jan 2026 Bayar QRIS WARUNG",
    "Rp50.000 Rp1.100.000",
    "Total Uang Masuk Rp250.000",
    "Total Uang Keluar Rp150.000",
    "Saldo Akhir Rp1.100.000",
    "Halaman 1 dari 1",
]

DEBIT_CREDIT_COLUMNS = [
    "REKENING KORAN",
    "Periode : 01/01/26 s/d 31/01/26",
    "Tanggal Keterangan Debet Kredit Saldo",
    "01/01/26 SALDO AWAL 500,000.00",
    "05/01/26 BIAYA ADM 10,000.00 0.00 490,000.00",
    "07/01/26 SETORAN TUNAI 0.00 100,000.00 590,000.00",
]

MARKERS_NO_OPENING = [
    "02-01-2026 TRF KE VENDOR 75.000,00 DB 925.000,00",
    "03-01-2026 TRF DARI PELANGGAN 25.000,00 CR 950.000,00",
    "04-01-2026 CATATAN TANPA SALDO 5.000,00",
]


def test_money_tokens():
    values = [
        (m.value, m.sign)
        for m in money_tokens("-Rp100.000 Rp900.000 75.000,00 DB 1,234.50 +12.00")
    ]
    assert values == [
        (100_000, -1),
        (900_000, None),
        (75_000, -1),
        (1_234, None),
        (12, 1),
    ]
    assert money_tokens("ref 8890406 jam 10:15") == []
    assert [m.value for m in money_tokens("Total Uang Masuk Rp0")] == [0]
    assert money_tokens("Periode 01/01/26 - 31/01/26") == []


def test_signed_rows_with_summary():
    rows, summary, unreadable = parse_generic_statement(SIGNED_WITH_SUMMARY)
    assert unreadable == []
    assert summary == {
        "period_start": "2026-01-01",
        "period_end": "2026-01-31",
        "opening_balance": 1_000_000,
        "closing_balance": 1_100_000,
        "total_in": 250_000,
        "total_out": 150_000,
    }
    assert [(r[2], r[3], r[4]) for r in rows] == [
        (100_000, 0, 900_000),
        (0, 250_000, 1_150_000),
        (50_000, 0, 1_100_000),
    ]
    assert rows[0][0] == datetime(2026, 1, 1, 10, 15)
    assert rows[0][1] == "Transfer ke SITI AMINAH"
    assert rows[2][1] == "Bayar QRIS WARUNG"


def test_debit_credit_columns_and_opening_row():
    rows, summary, unreadable = parse_generic_statement(DEBIT_CREDIT_COLUMNS)
    assert summary is None
    assert unreadable == []
    assert [(r[1], r[2], r[3], r[4]) for r in rows] == [
        ("BIAYA ADM", 10_000, 0, 490_000),
        ("SETORAN TUNAI", 0, 100_000, 590_000),
    ]


def test_markers_without_opening_and_unreadable_row():
    rows, _, unreadable = parse_generic_statement(MARKERS_NO_OPENING)
    assert [(r[2], r[3], r[4]) for r in rows] == [
        (75_000, 0, 925_000),
        (0, 25_000, 950_000),
    ]
    assert unreadable == ["2026-01-04 CATATAN TANPA SALDO"]


COLUMNAR_OUT_OF_ORDER = [
    "Laporan Mutasi Rekening",
    "Periode: 1 - 31 Januari 2026",
    "Saldo Awal Total Pemasukan Total Pengeluaran Saldo Akhir",
    "1,000,000 +239,661 -105,000 1,134,661",
    "Tanggal & Waktu Rincian Transaksi Nominal (IDR) Saldo (IDR)",
    "13 Jan 2026 Transfer 900,000",
    "10:53:52 WIB VENDOR SATU -100,000",
    "13 Jan 2026 Transfer",
    "11:36:53 WIB PELANGGAN +239,000 1,139,000",
    "31 Jan 2026 Lainnya +661 1,139,661",
    "23:59:59 WIB Bunga",
    "31 Jan 2026 Biaya -5,000 1,134,661",
    "Saldo Akhir 1,134,661",
    "04/06/2026 16:27:32 Created By SYSTEM",
]


def test_columnar_summary_balance_first_and_bare_signed_amounts():
    rows, summary, unreadable = parse_generic_statement(COLUMNAR_OUT_OF_ORDER)
    assert unreadable == []
    assert summary == {
        "period_start": "2026-01-01",
        "period_end": "2026-01-31",
        "opening_balance": 1_000_000,
        "total_in": 239_661,
        "total_out": 105_000,
        "closing_balance": 1_134_661,
    }
    assert [(r[2], r[3], r[4]) for r in rows] == [
        (100_000, 0, 900_000),
        (0, 239_000, 1_139_000),
        (0, 661, 1_139_661),
        (5_000, 0, 1_134_661),
    ]


def test_node_reads_text_statement_of_other_bank(px, tmp_path):
    pdf = write_text_pdf(
        tmp_path / "Mutasi Rekening Jago-Januari 2026.pdf", SIGNED_WITH_SUMMARY
    )
    document = normalize({"source": "upload", "path": str(pdf)})
    assert document["account"] == "Bank Jago"
    state = {"period": "2026-01", "documents": [document]}
    out = parse_mutation(state, runtime_for(px))
    assert out["issues"] == []
    assert [l["account"] for l in out["bank_lines"]] == ["Bank Jago"] * 3
    assert out["statement_summaries"][0]["closing_balance"] == 1_100_000

    full = {
        "period": "2026-01",
        **out,
        "book_entries": [],
        "evidences": [{"account": "Bank Jago"}],
    }
    assert check_bank_balances(full) == []
    assert check_statement_coverage(full) == []


class LinesOcr:
    def __init__(self, lines):
        self.lines = lines

    def read(self, image):
        return text_page(self.lines)


def test_node_reads_scanned_statement_of_other_bank(px, tmp_path):
    pdf = write_scanned_pdf(tmp_path / "Mutasi Jago Januari 2026.pdf")
    state = {
        "period": "2026-01",
        "documents": [normalize({"source": "upload", "path": str(pdf)})],
    }
    out = parse_mutation(state, runtime_for(px, ocr=LinesOcr(SIGNED_WITH_SUMMARY)))
    assert out["issues"] == []
    assert len(out["bank_lines"]) == 3
    assert out["bank_lines"][0]["account"] == "Bank Jago"


def test_node_reports_missing_summary(px, tmp_path):
    pdf = write_text_pdf(
        tmp_path / "Mutasi Rekening Jago-Januari 2026.pdf", DEBIT_CREDIT_COLUMNS
    )
    state = {
        "period": "2026-01",
        "documents": [normalize({"source": "upload", "path": str(pdf)})],
    }
    out = parse_mutation(state, runtime_for(px))
    assert [i["code"] for i in out["issues"]] == ["summary_missing"]
    assert len(out["bank_lines"]) == 2
