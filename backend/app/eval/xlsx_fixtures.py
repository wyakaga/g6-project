"""Synthetic Cash Report (.xlsx) fixture generator and loader for evaluation.

Generates reproducible evaluation workbooks for:
- Bank Nusantara
- Bank Swadaya
- Kas Operasional
covering periods 2026-01, 2026-02, and 2026-03.
Fictional company name: PT Contoh Komoditi Nusantara.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any
import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill

DATA_DIR = Path(__file__).parent / "data"

HEADERS = [
    "NO",
    "TANGGAL",
    "KETERANGAN",
    "KATEGORI",
    "PENERIMAAN (MASUK)",
    "PENGELUARAN (KELUAR)",
    "DEBET",
    "KREDIT",
    "SALDO",
    "KET",
]


def _style_header(ws, row_idx: int) -> None:
    header_fill = PatternFill(
        start_color="D9E1F2", end_color="D9E1F2", fill_type="solid"
    )
    header_font = Font(bold=True, size=10)
    for col_idx in range(1, len(HEADERS) + 1):
        cell = ws.cell(row=row_idx, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")


def _write_sheet(
    ws,
    title_text: str,
    period_text: str,
    company_text: str,
    opening_balance: int,
    rows_data: list[list[Any]],
    footer_label: str = "SUB TOTAL",
) -> None:
    ws.cell(row=1, column=1, value=title_text).font = Font(bold=True, size=12)
    ws.cell(row=2, column=1, value=period_text).font = Font(bold=True, size=11)
    ws.cell(row=3, column=1, value=company_text).font = Font(italic=True, size=10)

    header_row = 5
    for col_idx, h in enumerate(HEADERS, start=1):
        ws.cell(row=header_row, column=col_idx, value=h)
    _style_header(ws, header_row)

    # Opening balance row
    opening_row = 6
    ws.cell(row=opening_row, column=1, value=1)
    ws.cell(
        row=opening_row,
        column=2,
        value="2026-01-01"
        if "Januari" in period_text
        else ("2026-02-01" if "Februari" in period_text else "2026-03-01"),
    )
    ws.cell(row=opening_row, column=3, value="Saldo Awal")
    ws.cell(row=opening_row, column=9, value=opening_balance)

    curr_row = 7
    total_in = 0
    total_out = 0
    curr_balance = opening_balance

    for item in rows_data:
        # item: [no, tanggal, keterangan, kategori, note_in, note_out, debet, kredit, ket]
        no_val, tx_date, desc, cat, n_in, n_out, deb, kre, ket = item
        deb_int = int(deb) if deb is not None else 0
        kre_int = int(kre) if kre is not None else 0
        total_in += deb_int
        total_out += kre_int
        curr_balance = curr_balance + deb_int - kre_int

        ws.cell(row=curr_row, column=1, value=no_val)
        ws.cell(row=curr_row, column=2, value=tx_date)
        ws.cell(row=curr_row, column=3, value=desc)
        ws.cell(row=curr_row, column=4, value=cat)
        ws.cell(row=curr_row, column=5, value=n_in)
        ws.cell(row=curr_row, column=6, value=n_out)
        ws.cell(row=curr_row, column=7, value=deb)
        ws.cell(row=curr_row, column=8, value=kre)
        ws.cell(row=curr_row, column=9, value=curr_balance)
        ws.cell(row=curr_row, column=10, value=ket)
        curr_row += 1

    # Footer rows
    ws.cell(row=curr_row, column=3, value=footer_label).font = Font(bold=True)
    ws.cell(row=curr_row, column=7, value=total_in).font = Font(bold=True)
    ws.cell(row=curr_row, column=8, value=total_out).font = Font(bold=True)
    curr_row += 1

    ws.cell(row=curr_row, column=3, value="SISA SALDO").font = Font(bold=True)
    ws.cell(row=curr_row, column=9, value=curr_balance).font = Font(bold=True)
    curr_row += 1

    ws.cell(row=curr_row, column=3, value="Disetujui Oleh,").font = Font(italic=True)


def create_bank_nusantara_workbook(out_path: Path | str) -> Path:
    wb = openpyxl.Workbook()
    # Sheet 1: Jan 26
    ws_jan = wb.active
    ws_jan.title = "Cash Report Jan 26"
    jan_rows = [
        [
            2,
            "2026-01-03",
            "Transfer penjualan reseller Surabaya",
            "Pendapatan Usaha (Penjualan Produk)",
            "Reseller Surabaya",
            None,
            25_000_000,
            None,
            "Lengkap",
        ],
        [
            3,
            "2026-01-05",
            "Beli tepung mocaf 1 ton vendor Magelang",
            "Bahan Baku",
            None,
            "Vendor Magelang",
            None,
            12_500_000,
            "Lengkap",
        ],
        [
            4,
            "2026-01-08",
            "Gaji tim produksi 5 orang",
            "Biaya-Gaji Karyawan",
            None,
            "Karyawan",
            None,
            6_500_000,
            "Transfer Bank",
        ],
        [
            5,
            "2026-01-14",
            "Beli mesin continuous sealer",
            "Pembelian Aset",
            None,
            "Toko Mesin",
            None,
            7_500_000,
            "Nota & Garansi",
        ],
        [
            6,
            "2026-01-16",
            "Terima transfer dana internal dari Bank Swadaya",
            "Transfer Antar Rekening",
            "Bank Swadaya",
            None,
            5_000_000,
            None,
            "Mutasi Bank",
        ],
        [
            7,
            "2026-01-20",
            "Setoran PPh final MPN",
            "Pajak",
            None,
            "Kas Negara",
            None,
            500_000,
            "BPN Pajak",
        ],
        [
            8,
            "2026-01-31",
            "Bunga jasa giro Bank Nusantara",
            "Pendapatan Bunga",
            "Bank",
            None,
            35_000,
            None,
            "Otomatis Bank",
        ],
        [
            9,
            None,
            "Biaya administrasi bulanan Bank Nusantara",
            "Biaya Admin Bank",
            None,
            "Bank",
            None,
            25_000,
            "Otomatis Bank",
        ],
    ]
    _write_sheet(
        ws_jan,
        "LAPORAN KAS MASUK DAN KELUAR",
        "Periode Januari 2026",
        "PT CONTOH KOMODITI NUSANTARA",
        50_000_000,
        jan_rows,
    )

    # Sheet 2: Feb 26
    ws_feb = wb.create_sheet(title="Cash Report Feb 26")
    feb_rows = [
        [
            2,
            "2026-02-05",
            "Penjualan distributor Semarang",
            "Pendapatan Usaha (Penjualan Produk)",
            "Distributor Semarang",
            None,
            30_000_000,
            None,
            "Lengkap",
        ],
        [
            3,
            "2026-02-10",
            "Beli tepung mocaf vendor Magelang",
            "Bahan Baku",
            None,
            "Vendor Magelang",
            None,
            15_000_000,
            "Lengkap",
        ],
        [
            4,
            "2026-02-28",
            "Biaya administrasi bulanan Bank Nusantara",
            "Biaya Admin Bank",
            None,
            "Bank",
            None,
            25_000,
            "Otomatis Bank",
        ],
    ]
    _write_sheet(
        ws_feb,
        "LAPORAN KAS MASUK DAN KELUAR",
        "Periode Februari 2026",
        "PT CONTOH KOMODITI NUSANTARA",
        53_010_000,
        feb_rows,
    )

    # Sheet 3: Mar 26
    ws_mar = wb.create_sheet(title="Cash Report Mar 26")
    mar_rows = [
        [
            2,
            "2026-03-08",
            "Penjualan agen Jogja",
            "Pendapatan Usaha (Penjualan Produk)",
            "Agen Jogja",
            None,
            28_000_000,
            None,
            "Lengkap",
        ],
        [
            3,
            "2026-03-15",
            "Gaji tim produksi 5 orang",
            "Biaya-Gaji Karyawan",
            None,
            "Karyawan",
            None,
            7_000_000,
            "Transfer Bank",
        ],
        [
            4,
            "2026-03-31",
            "Biaya administrasi bulanan Bank Nusantara",
            "Biaya Admin Bank",
            None,
            "Bank",
            None,
            25_000,
            "Otomatis Bank",
        ],
    ]
    _write_sheet(
        ws_mar,
        "LAPORAN KAS MASUK DAN KELUAR",
        "Periode Maret 2026",
        "PT CONTOH KOMODITI NUSANTARA",
        67_985_000,
        mar_rows,
    )

    p = Path(out_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    wb.save(p)
    return p


def create_bank_swadaya_workbook(out_path: Path | str) -> Path:
    wb = openpyxl.Workbook()
    # Sheet 1: Salinan dari Jan 26 (tests Salinan prefix)
    ws_jan = wb.active
    ws_jan.title = "Salinan dari Jan 26"
    jan_rows = [
        [
            2,
            "2026-01-12",
            "Penerimaan marketplace Tokopedia",
            "Pendapatan Usaha (Penjualan Produk)",
            "Tokopedia",
            None,
            18_000_000,
            None,
            "Lengkap",
        ],
        [
            3,
            "2026-01-15",
            "Beli tepung beras dan jagung",
            "Bahan Baku",
            None,
            "Toko Tani",
            None,
            4_200_000,
            "Lengkap",
        ],
        [
            4,
            "2026-01-16",
            "Transfer dana internal Bank Swadaya ke Bank Nusantara",
            "Transfer Antar Rekening",
            None,
            "Bank Nusantara",
            None,
            5_000_000,
            "Transfer Bank",
        ],
    ]
    _write_sheet(
        ws_jan,
        "LAPORAN KAS MASUK DAN KELUAR",
        "Periode Januari 2026",
        "PT CONTOH KOMODITI NUSANTARA",
        30_000_000,
        jan_rows,
    )

    # Sheet 2: Salinan dari Feb 26
    ws_feb = wb.create_sheet(title="Salinan dari Feb 26")
    feb_rows = [
        [
            2,
            "2026-02-14",
            "Penerimaan marketplace Shopee",
            "Pendapatan Usaha (Penjualan Produk)",
            "Shopee",
            None,
            22_000_000,
            None,
            "Lengkap",
        ],
        [
            3,
            "2026-02-20",
            "Beli kemasan standing pouch",
            "Biaya-Perlengkapan Kantor dan Administrasi",
            None,
            "Pabrik Plastik",
            None,
            3_500_000,
            "Nota Lunas",
        ],
    ]
    _write_sheet(
        ws_feb,
        "LAPORAN KAS MASUK DAN KELUAR",
        "Periode Februari 2026",
        "PT CONTOH KOMODITI NUSANTARA",
        38_800_000,
        feb_rows,
    )

    # Sheet 3: Salinan dari Mar 26
    ws_mar = wb.create_sheet(title="Salinan dari Mar 26")
    mar_rows = [
        [
            2,
            "2026-03-12",
            "Penerimaan marketplace Tokopedia",
            "Pendapatan Usaha (Penjualan Produk)",
            "Tokopedia",
            None,
            20_000_000,
            None,
            "Lengkap",
        ],
        [
            3,
            "2026-03-18",
            "Beli bumbu seasoning tempeh",
            "Bahan Baku",
            None,
            "Distributor Rempah",
            None,
            2_800_000,
            "Lengkap",
        ],
    ]
    _write_sheet(
        ws_mar,
        "LAPORAN KAS MASUK DAN KELUAR",
        "Periode Maret 2026",
        "PT CONTOH KOMODITI NUSANTARA",
        57_300_000,
        mar_rows,
    )

    p = Path(out_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    wb.save(p)
    return p


def create_operasional_workbook(out_path: Path | str) -> Path:
    wb = openpyxl.Workbook()
    # Sheet 1: Cash Report Jan 26
    ws_jan = wb.active
    ws_jan.title = "Cash Report Jan 26"
    jan_rows = [
        [
            2,
            "2026-01-10",
            "Bayar ongkir ekspedisi kardus",
            "Biaya-Ongkir",
            None,
            "Kurir Logistik",
            None,
            120_000,
            "Nota Ekspedisi",
        ],
        [
            3,
            "2026-01-18",
            "Tagihan listrik pabrik dan internet",
            "Biaya-Operasional",
            None,
            "PLN & Telkom",
            None,
            1_800_000,
            "Struk Pembayaran",
        ],
        [
            4,
            "2026-01-22",
            "Beli ATK dan nota kontan",
            "Biaya-Perlengkapan Kantor dan Administrasi",
            None,
            "Toko ATK",
            None,
            450_000,
            "Nota Kontan",
        ],
    ]
    _write_sheet(
        ws_jan,
        "LAPORAN KAS OPERASIONAL HARIAN",
        "Periode Januari 2026",
        "PT CONTOH KOMODITI NUSANTARA",
        5_000_000,
        jan_rows,
    )

    # Sheet 2: Cash Report Feb 26
    ws_feb = wb.create_sheet(title="Cash Report Feb 26")
    feb_rows = [
        [
            2,
            "2026-02-08",
            "Bayar ongkir ekspedisi cargo",
            "Biaya-Ongkir",
            None,
            "Cargo Cepat",
            None,
            250_000,
            "Resi Asli",
        ],
        [
            3,
            "2026-02-18",
            "Tagihan listrik pabrik",
            "Biaya-Operasional",
            None,
            "PLN",
            None,
            1_650_000,
            "Struk PLN",
        ],
    ]
    _write_sheet(
        ws_feb,
        "LAPORAN KAS OPERASIONAL HARIAN",
        "Periode Februari 2026",
        "PT CONTOH KOMODITI NUSANTARA",
        2_630_000,
        feb_rows,
    )

    # Sheet 3: Cash Report Mar 26
    ws_mar = wb.create_sheet(title="Cash Report Mar 26")
    mar_rows = [
        [
            2,
            "2026-03-05",
            "Isi ulang kas operasional tunai",
            "Transfer Antar Rekening",
            "Tarik Tunai",
            None,
            3_000_000,
            None,
            "Kwitansi Internal",
        ],
        [
            3,
            "2026-03-10",
            "Biaya konsumsi lembur produksi",
            "Biaya-Konsumsi",
            None,
            "Katering Barokah",
            None,
            400_000,
            "Nota",
        ],
    ]
    _write_sheet(
        ws_mar,
        "LAPORAN KAS OPERASIONAL HARIAN",
        "Periode Maret 2026",
        "PT CONTOH KOMODITI NUSANTARA",
        730_000,
        mar_rows,
    )

    p = Path(out_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    wb.save(p)
    return p


def generate_eval_xlsx(out_dir: Path | str | None = None) -> list[Path]:
    """Generate the 3 evaluation Excel files."""
    dest = Path(out_dir) if out_dir is not None else DATA_DIR
    dest.mkdir(parents=True, exist_ok=True)

    paths = [
        create_bank_nusantara_workbook(
            dest / "Cash Report Bank Nusantara-PT Contoh Komoditi 2026.xlsx"
        ),
        create_bank_swadaya_workbook(
            dest / "Cash Report Bank Swadaya-PT Contoh Komoditi 2026.xlsx"
        ),
        create_operasional_workbook(
            dest / "Cash Report Operasional-PT Contoh Komoditi 2026.xlsx"
        ),
    ]
    return paths


if __name__ == "__main__":
    generated = generate_eval_xlsx()
    for p in generated:
        print(f"Generated eval workbook: {p.resolve()}")
