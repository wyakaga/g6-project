from __future__ import annotations

from collections import Counter

from app.ingestion.runner import collect_inputs, run_ingestion

from .conftest import text_page, write_text_pdf

JAGO_RECEIPT = [
    "Jago syariah",
    "SITI AMINAH",
    "BCA·000111 Jago",
    "Rp100.000",
    "ID Transaksi",
    "260101SYATIDJ1",
    "Sumber akun",
    "Budi Santoso",
    "Tanggal & waktu transaksi",
    "01 Jan 2026, 10:15 WIB",
    "Catatan",
    "Ongkir Affiliate Jago syariah",
    "Resi ini merupakan bukti transaksi yang sah",
]


def pocket_statement(
    name: str, opening: int, rows: list[tuple[str, str, int]]
) -> list[str]:
    lines = [
        f"Kantong {name}",
        "Periode 01/01/2026 - 31/01/2026",
        f"Saldo Awal Rp{opening:,}".replace(",", "."),
    ]
    balance = opening
    for when, description, signed in rows:
        balance += signed
        sign = "+" if signed > 0 else "-"
        lines.append(
            f"{when} {description} {sign}Rp{abs(signed):,} Rp{balance:,}".replace(
                ",", "."
            )
        )
    total_in = sum(s for _, _, s in rows if s > 0)
    total_out = -sum(s for _, _, s in rows if s < 0)
    lines += [
        f"Total Uang Masuk Rp{total_in:,}".replace(",", "."),
        f"Total Uang Keluar Rp{total_out:,}".replace(",", "."),
        f"Saldo Akhir Rp{balance:,}".replace(",", "."),
    ]
    return lines


class JagoReceiptOcr:
    def read(self, image: bytes):
        return text_page(JAGO_RECEIPT)


def test_two_jago_pockets_and_a_jago_receipt(px, tmp_path):
    folder = tmp_path / "jago"
    folder.mkdir()
    write_text_pdf(
        folder / "Mutasi Jago Kantong Utama Januari 2026.pdf",
        pocket_statement(
            "Utama",
            1_000_000,
            [
                ("01 Jan 2026 10:15", "Transfer ke SITI AMINAH", -100_000),
                ("05 Jan 2026 09:00", "Terima dari PELANGGAN", 300_000),
            ],
        ),
    )
    write_text_pdf(
        folder / "Mutasi Jago Kantong Operasional Januari 2026.pdf",
        pocket_statement(
            "Operasional",
            200_000,
            [("03 Jan 2026 12:00", "Bayar QRIS WARUNG", -20_000)],
        ),
    )
    (folder / "photo_jago.jpg").write_bytes(b"\xff\xd8\xff jago receipt")

    out = run_ingestion(
        collect_inputs([folder]), "2026-01", px=px, ocr=JagoReceiptOcr(), run_id="jago"
    )

    assert out["issues"] == []
    assert Counter(l["account"] for l in out["bank_lines"]) == {"Bank Jago": 3}
    assert sorted(s["closing_balance"] for s in out["statement_summaries"]) == [
        180_000,
        1_200_000,
    ]
    receipt = out["evidences"][0]
    assert (receipt["channel"], receipt["account"], receipt["amount"]) == (
        "Bank Jago",
        "Bank Jago",
        100_000,
    )
    assert receipt["date"] == "2026-01-01T10:15:00"
    first_line = next(
        l for l in out["bank_lines"] if l["description"] == "Transfer ke SITI AMINAH"
    )
    assert first_line["posted_at"] == receipt["date"]
    assert first_line["amount"] == receipt["amount"]
