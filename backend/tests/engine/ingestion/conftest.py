from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pymupdf
import pytest
from openpyxl import Workbook

from app.ingestion.context import IngestContext
from app.ingestion.ocr import OcrPage, OcrWord

PAGE_WIDTH = 1700


class FakeSpan:
    def __init__(self) -> None:
        self.attributes: dict = {}

    def set_attribute(self, key, value) -> None:
        self.attributes[key] = value


class FakePhoenix:
    def __init__(self) -> None:
        self.spans: list[tuple[str, FakeSpan]] = []

    @contextmanager
    def _span(self, name: str, **_):
        span = FakeSpan()
        self.spans.append((name, span))
        yield span

    def run(self, run_id, name="close-the-books", **attrs):
        return self._span(run_id, **attrs)

    def node(self, name, **attrs):
        return self._span(name, **attrs)

    def tool(self, name, **attrs):
        return self._span(name, **attrs)

    def gate(self, name, passed, **attrs):
        return self._span(name, **attrs)

    def llm_call(self, name, model, **attrs):
        return self._span(name, **attrs)


class FakeLlm:
    def __init__(self, reply=None, model: str = "fake-llm") -> None:
        self.model = model
        self.reply = reply or (
            lambda messages: "- gambar contoh: kolom KATEGORI berisi Bahan Baku"
        )
        self.calls: list[list[dict]] = []

    def complete(self, messages, *, max_tokens=2000, json_mode=False):
        from app.llm.client import LlmResult

        self.calls.append(messages)
        return LlmResult(
            text=self.reply(messages), model=self.model, tokens_in=10, tokens_out=5
        )


@pytest.fixture
def llm() -> FakeLlm:
    return FakeLlm()


@pytest.fixture
def embedder():
    from app.rag.embedder import HashingEmbedder

    return HashingEmbedder()


def write_pdf_with_image(path: Path, lines: list[str]) -> Path:
    pixmap = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 20, 20), 0)
    pixmap.clear_with(200)
    pdf = pymupdf.open()
    page = pdf.new_page()
    for i, line in enumerate(lines):
        page.insert_text((40, 40 + 13 * i), line, fontsize=9)
    page.insert_image(pymupdf.Rect(40, 400, 240, 500), stream=pixmap.tobytes("png"))
    pdf.save(path)
    return path


@pytest.fixture
def px() -> FakePhoenix:
    return FakePhoenix()


def runtime_for(px, **context) -> SimpleNamespace:
    return SimpleNamespace(context=IngestContext(px=px, **context))


def word(text: str, x_fraction: float, cy: float, width: int = PAGE_WIDTH) -> OcrWord:
    cx = x_fraction * width
    return OcrWord(text, cx - 40, cy - 10, cx + 40, cy + 10)


def text_page(lines: list[str]) -> OcrPage:
    return OcrPage(
        width=800,
        height=40 * len(lines) + 40,
        words=[
            OcrWord(line, 20, 40 * i, 600, 40 * i + 20) for i, line in enumerate(lines)
        ],
    )


BNI_ROWS = [
    ("01 Jan 2026", "10:00:00 WIB", "BNI - PT VENDOR SATU", "-100,000", "900,000"),
    ("02 Jan 2026", "11:30:15 WIB", "BCA - PELANGGAN DUA", "+250,000", "1,150,000"),
    ("03 Jan 2026", "09:05:00 WIB", "BNI - PT VENDOR TIGA", "50,000", "1,100,000"),
]


def bni_page(
    rows=BNI_ROWS,
    opening="1,000,000",
    total_in="+250,000",
    total_out="-150,000",
    closing="1,100,000",
) -> OcrPage:
    words = [
        word("Periode: 1 - 31 Januari 2026", 0.84, 180),
        word("Saldo Awal", 0.18, 441),
        word("Total Pemasukan", 0.39, 441),
        word("Total Pengeluaran", 0.61, 441),
        word("Saldo Akhir", 0.82, 441),
        word(opening, 0.18, 475),
        word(total_in, 0.39, 475),
        word(total_out, 0.61, 475),
        word(closing, 0.82, 475),
        word("Saldo Awal", 0.25, 710),
        word(opening, 0.88, 711),
    ]
    y = 796
    for day, time, description, amount, balance in rows:
        words += [
            word(day, 0.16, y),
            word("Transfer", 0.24, y + 1),
            word(amount, 0.68, y + 20),
            word(balance, 0.88, y + 20),
            word(time, 0.16, y + 35),
            word(description, 0.36, y + 35),
        ]
        y += 105
    return OcrPage(width=PAGE_WIDTH, height=2200, words=words)


TRANSFER_RECEIPT = [
    "BNI",
    "Transaksi Berhasil",
    "Rekening Tujuan 1234567890",
    "Nama Penerima PT CONTOH",
    "SEJAHTERA",
    "Tanggal 01-01-2026",
    "Transaksi",
    "Waktu Transaksi 10:00:00 WIB",
    "Nama Pengirim BUDI SANTOSO",
    "Nominal 100.000",
    "Fee 0",
    "Total 100.000",
    "Keterangan Tepung beras",
    "dan jagung",
]


class FakeOcrEngine:
    def __init__(self) -> None:
        self.calls = 0

    def read(self, image: bytes) -> OcrPage:
        self.calls += 1
        if image.startswith(b"\x89PNG"):
            return bni_page()
        return text_page(TRANSFER_RECEIPT)


def bri_statement_lines(
    opening: int, rows: list[tuple[str, str, int, int]]
) -> list[str]:
    lines = [
        "No. Rekening",
        "Account No",
        ": 000111222333444",
        "Tanggal Transaksi",
        "Transaction Date",
        "Uraian Transaksi",
        "Debet",
        "Kredit",
        "Saldo",
    ]
    balance = opening
    for posted, description, debit, credit in rows:
        balance = balance - debit + credit
        lines += [
            posted,
            description,
            "8890401",
            f"{debit:,.2f}",
            f"{credit:,.2f}",
            f"{balance:,.2f}",
        ]
    total_out = sum(r[2] for r in rows)
    total_in = sum(r[3] for r in rows)
    lines += [
        "Saldo Awal",
        "Opening Balance",
        "Total Transaksi Debet",
        "Total Debit Transaction",
        "Total Transaksi Kredit",
        "Total Credit Transaction",
        "Saldo Akhir",
        "Closing Balance",
        f"{opening:,.2f}",
        f"{total_out:,.2f}",
        f"{total_in:,.2f}",
        f"{balance:,.2f}",
        "Periode Transaksi",
        "Transaction Period",
        ":",
        "01/01/26 - 31/01/26",
    ]
    return lines


BRI_ROWS = [
    ("07/01/26 11:15:39", "MPN 0001 IBIZ", 500_000, 0),
    ("09/01/26 21:17:41", "IBIZ TO VENDOR", 1_250_000, 0),
    ("20/01/26 23:59:59", "Interest on Account", 0, 10_000),
]


def write_text_pdf(path: Path, lines: list[str]) -> Path:
    pdf = pymupdf.open()
    per_page = 55
    for start in range(0, len(lines), per_page):
        page = pdf.new_page()
        for i, line in enumerate(lines[start : start + per_page]):
            page.insert_text((40, 40 + 13 * i), line, fontsize=9)
    pdf.save(path)
    return path


def write_scanned_pdf(path: Path, pages: int = 1) -> Path:
    pixmap = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 20, 20), 0)
    pixmap.clear_with(255)
    pdf = pymupdf.open()
    for _ in range(pages):
        pdf.new_page().insert_image(
            pymupdf.Rect(0, 0, 200, 200), stream=pixmap.tobytes("png")
        )
    pdf.save(path)
    return path


HEADER = [
    "TANGGAL INPUT DAN NAMA ADMIN",
    "TANGGAL TRANSAKSI",
    "KETERANGAN",
    "KATEGORI",
    "KETERANGAN UANG MASUK",
    "KETERANGAN UANG KELUAR",
    "DEBET",
    "KREDIT",
    "SALDO",
    "LAMPIRAN NOTA",
]


def add_cash_sheet(
    wb: Workbook, title: str, period_text: str, opening: int, rows: list[tuple]
) -> None:
    ws = wb.create_sheet(title)
    ws.append(["PT Contoh"])
    ws.append(["Cash Report"])
    ws.append([period_text])
    ws.append(HEADER)
    ws.append(
        [
            "admin",
            datetime(2026, 1, 1),
            "Saldo Awal",
            "Saldo Awal",
            None,
            None,
            opening,
            None,
            opening,
            None,
        ]
    )
    balance = opening
    for tx_date, description, category, amount_in, amount_out in rows:
        balance = balance + (amount_in or 0) - (amount_out or 0)
        ws.append(
            [
                None,
                tx_date,
                description,
                category,
                "BRI" if amount_in else None,
                "Keluar (Pembayaran)" if amount_out else None,
                amount_in,
                amount_out,
                balance,
                None,
            ]
        )
    ws.append([None, "SUB TOTAL", None, None, None, None, 999, 999, None, None])


CASH_ROWS = [
    (datetime(2026, 1, 7), "Biaya MPN", "Transfer Antar Bank", None, 500_000),
    (None, "Biaya transfer vendor", "Bahan Baku", None, 1_250_000),
    ("20-Jan-26", "Bunga", "Bunga", 10_000, None),
]


def write_cash_report(path: Path) -> Path:
    wb = Workbook()
    wb.remove(wb.active)
    add_cash_sheet(
        wb,
        "Cash Report- Januari 2026",
        "Periode Januari 2026",
        5_000_000,
        CASH_ROWS[:1],
    )
    add_cash_sheet(
        wb,
        "Salinan dari Cash Report- Janua",
        "Periode Januari 2026",
        5_000_000,
        CASH_ROWS,
    )
    add_cash_sheet(
        wb, "Cash Report- Februari 2026", "Periode Februari 2026", 3_260_000, []
    )
    wb.save(path)
    return path


@pytest.fixture
def dataset(tmp_path: Path) -> Path:
    folder = tmp_path / "dataset"
    (folder / "Bukti").mkdir(parents=True)
    write_text_pdf(
        folder / "Mutasi Rekening BRI-Januari 2026.pdf",
        bri_statement_lines(5_000_000, BRI_ROWS),
    )
    write_scanned_pdf(folder / "BNI_Mutasi_Januari_2026.pdf")
    write_cash_report(folder / "Cash Report BRI-PT Contoh.xlsx")
    (folder / "Bukti" / "photo_1.jpg").write_bytes(b"\xff\xd8\xff receipt one")
    (folder / "Bukti" / "photo_1_copy.jpg").write_bytes(b"\xff\xd8\xff receipt one")
    (folder / "Bukti" / "photo_2.jpg").write_bytes(b"\xff\xd8\xff receipt two")
    write_text_pdf(folder / "Draft SOP Pencatatan Uang Keluar.pdf", SOP_LINES)
    write_docx(folder / "Q&A Contoh.docx", QA_PARAGRAPHS)
    (folder / "notes.txt").write_text("not a supported file")
    return folder


SOP_LINES = [
    "DRAFT SOP PENCATATAN UANG KELUAR",
    "A. Tujuan",
    "1. Memastikan seluruh transaksi uang keluar tercatat.",
    "B. Pengertian",
    "Pencatatan uang keluar adalah proses mencatat setiap pengeluaran.",
    "C. Kategori",
    "Pembelian bahan produksi Bahan Baku",
    "Pembayaran jasa pengiriman Biaya-Ongkir",
]

QA_PARAGRAPHS = [
    "No",
    "Pertanyaan",
    "Jawaban",
    "Rekening dan Sumber Data",
    "1",
    "Rekening apa saja yang dipakai?",
    "BRI, BNI, Bank Jago & Kas Operasional",
    "2",
    "Apakah mutasi sudah lengkap?",
    "Akan dicek",
    "Kategori",
    "3",
    "Bunga masuk kategori apa?",
    "Bunga masuk kategori sendiri.",
]


def write_docx(path: Path, paragraphs: list[str]) -> Path:
    import zipfile
    from xml.sax.saxutils import escape

    body = "".join(
        f'<w:p><w:pPr><w:pBdr><w:top w:val="nil"/></w:pBdr></w:pPr>'
        f'<w:r><w:t xml:space="preserve">{escape(text)}</w:t></w:r></w:p>'
        for text in paragraphs
    )
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?><w:document '
        'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body><w:tbl><w:tblPr/><w:tr><w:tc><w:tcPr/>{body}</w:tc></w:tr></w:tbl></w:body></w:document>"
    )
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("word/document.xml", xml)
    return path
