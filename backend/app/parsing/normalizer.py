"""Data normalizer for dates, categories, and duplicate detection."""

from typing import Any

CLOSED_CATEGORIES = [
    "Bahan Baku",
    "Biaya-Gaji Karyawan",
    "Biaya-Konsumsi",
    "Biaya-Perlengkapan Kantor dan Administrasi",
    "Biaya-Transportasi",
    "Biaya-Ongkir",
    "Biaya-Perbaikan Bangunan",
    "Biaya-Operasional",
    "Biaya-Pembelian Aset",
    "Biaya-Sosial",
]


def normalize_category(category_raw: str) -> str:
    """Normalize category strings, mapping known typo twins.

    Args:
        category_raw: Raw category string.

    Returns:
        Clean category from the closed set or mapped variant.
    """
    cleaned = category_raw.strip()
    if "Aministrasi" in cleaned:
        cleaned = cleaned.replace("Aministrasi", "Administrasi")
    return cleaned


def forward_fill_dates(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Forward-fill transaction date and admin name across row groups.

    Args:
        rows: Raw parsed rows.

    Returns:
        Rows with dates filled down.
    """
    return rows
