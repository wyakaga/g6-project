from __future__ import annotations

import pytest

from app.ingestion.receipt import find_datetime, parse_idr, parse_receipt

from .conftest import TRANSFER_RECEIPT


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("800.353", 800_353),
        ("Rp2.705.329", 2_705_329),
        ("Rp0", 0),
        ("Rp1,128,750", 1_128_750),
        ("Rp. 53.407,00", 53_407),
        ("IDR 515,000.00", 515_000),
        ("", None),
    ],
)
def test_parse_idr(text, expected):
    assert parse_idr(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Tanggal 01-01-2026\nWaktu Transaksi 16:28:32 WIB", "2026-01-01T16:28:32"),
        ("08January 2026 11:29:26 WIB", "2026-01-08T11:29:26"),
        ("01 Jan 2026, 17:05 WIB", "2026-01-01T17:05:00"),
        ("Tanggal 20-Jan-202608:56", "2026-01-20T08:56:00"),
        ("Waktu Transaksi 02:23:33 pm Tanggal 07/01/2026", "2026-01-07"),
        ("no date here", None),
    ],
)
def test_find_datetime(text, expected):
    assert find_datetime(text) == expected


def test_bni_transfer():
    e = parse_receipt("d", TRANSFER_RECEIPT)
    assert e["kind"] == "bukti_transfer"
    assert (e["amount"], e["fee"], e["total"]) == (100_000, 0, 100_000)
    assert e["date"] == "2026-01-01T10:00:00"
    assert e["payee"] == "PT CONTOH SEJAHTERA"
    assert e["payer"] == "BUDI SANTOSO"
    assert e["note"] == "Tepung beras dan jagung"


def test_flip():
    lines = [
        "flip ID #FT000000001",
        "Transaksi berhasil diproses",
        "08January 2026 11:29:26 WIB",
        "Rp640.000",
        "Penerima Siti Aminah",
        "Bank Penerima BCA",
        "Nomor Rekening 000111",
        "Catatan Transfer Mocaf 50 kg",
        "Pengirim Budi Santoso",
        "Transfer melalui PT Fliptech Lentera",
    ]
    e = parse_receipt("d", lines)
    assert e["kind"] == "bukti_transfer"
    assert e["amount"] == 640_000
    assert e["date"] == "2026-01-08T11:29:26"
    assert e["payee"] == "Siti Aminah"
    assert e["note"] == "Mocaf 50 kg"


def test_jago_strips_watermark():
    lines = [
        "Jago syariah",
        "SITI AMINAH",
        "BCA·000111 Jago",
        "Rp43.000",
        "Sumber akun",
        "Budi Santoso",
        "Tanggal & waktu transaksi",
        "03 Jan 2026, 08:57 WIB",
        "Catatan",
        "Ongkir Affiliate Jago syariah",
        "Resi ini merupakan bukti transaksi yang sah",
    ]
    e = parse_receipt("d", lines)
    assert e["amount"] == 43_000
    assert e["date"] == "2026-01-03T08:57:00"
    assert e["payee"] == "SITI AMINAH"
    assert e["note"] == "Ongkir Affiliate"


def test_payslip_period():
    lines = [
        "Slip Gaji Staff Produksi",
        "Bulan Desember 2025",
        "1 Desember 2025 Lembur Rp30,000",
        "Rp1,128,750",
    ]
    e = parse_receipt("d", lines)
    assert e["kind"] == "slip_gaji"
    assert e["date"] == "2025-12"
    assert e["total"] == 1_128_750


def test_generic_bill_with_admin_fee():
    lines = [
        "BNI",
        "Transaksi Berhasil",
        "Tanggal Transaksi 07-01-2026",
        "Jenis Transaksi Virtual Account Billing",
        "Total Tagihan Rp 256.800",
        "Biaya admin IDR 1.750",
        "Total Bayar 258550",
    ]
    e = parse_receipt("d", lines)
    assert (e["amount"], e["fee"], e["total"]) == (256_800, 1_750, 258_550)


def test_generic_skips_zero_amount_lines():
    lines = [
        "wondr by BNI",
        "Transaksi berhasil",
        "Rp80.000",
        "16 Jan 2026 · 12:46:35 WIB",
        "Detail transaksi",
        "Nominal Rp80.000",
        "Biaya admin Rp0",
        "Total Tagihan Rp0",
        "Total Rp80.000",
    ]
    e = parse_receipt("d", lines)
    assert (e["amount"], e["fee"], e["total"]) == (80_000, None, 80_000)


def test_generic_prefers_currency_amount():
    e = parse_receipt("d", ["Pesanan Saya", "Total 2 produk: Rp98.523"])
    assert e["total"] == 98_523


def test_empty():
    assert parse_receipt("d", []) is None


@pytest.mark.parametrize(
    ("lines", "channel", "account"),
    [
        (TRANSFER_RECEIPT, "BNI", "BNI"),
        (["flip ID #FT1", "Transaksi berhasil diproses", "Rp1.000"], "Flip", None),
        (["Jago syariah", "SITI", "Rp1.000", "Catatan", "x"], "Bank Jago", "Bank Jago"),
        (["BCA", "Transfer Berhasil", "IDR 1,000.00"], "BCA", None),
        (["bankjatim", "No Ref 1", "Total Rp1.000"], "Bank Jatim", None),
        (["Toko Kelontong", "Total Rp1.000"], None, None),
    ],
)
def test_channel_and_account(lines, channel, account):
    e = parse_receipt("d", lines)
    assert (e["channel"], e["account"]) == (channel, account)


def test_total_with_leading_symbols():
    lines = [
        "WARUNG CONTOH",
        "#0001 22/01/2026 15:54",
        "3x 16000 Rp48000",
        "***TOTAL Rp63000",
        "CASH Rp100000",
    ]
    e = parse_receipt("d", lines)
    assert e["total"] == 63_000
    assert e["date"] == "2026-01-22T15:54:00"


def test_shipping_fee_label():
    e = parse_receipt(
        "d", ["JTG cargo Kirim", "biaya kirim: 40,400.00 Tunai", "asuransi: 2,000.00"]
    )
    assert e["total"] == 40_400
