"""Reconciliation endpoints stub."""

from typing import Any

from fastapi import APIRouter

router = APIRouter()


@router.get("/status")
async def get_reconciliation_status(period: str = "2026-01") -> dict[str, Any]:
    """Get current period reconciliation summary.

    Args:
        period: Month in YYYY-MM format.

    Returns:
        Summary metrics including matched count, selisih count, and status.
    """
    return {
        "period": period,
        "status": "DRAFT",
        "matched_count": 0,
        "selisih_count": 0,
        "causes": {
            "belum_tercatat": 0,
            "nominal_salah": 0,
            "tanggal_salah": 0,
            "transfer_antar_rekening": 0,
            "biaya_administrasi_bank": 0,
            "transaksi_lain": 0,
        },
    }
