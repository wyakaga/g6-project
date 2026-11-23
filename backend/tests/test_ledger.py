"""Tests for ledger domain logic and invariants."""

from decimal import Decimal

import pytest

from app.ledger.invariants import (
    SaldoInvariantViolationError,
    check_saldo_invariant,
)
from app.ledger.pnl import compute_pnl


def test_saldo_invariant_passes_valid() -> None:
    """Invariant holds when saldo awal + debet - kredit == saldo akhir."""
    assert check_saldo_invariant(
        saldo_awal=Decimal("1000.00"),
        debet=Decimal("500.00"),
        kredit=Decimal("200.00"),
        saldo_akhir=Decimal("1300.00"),
    )


def test_saldo_invariant_fails_invalid() -> None:
    """Invariant raises SaldoInvariantViolationError when numbers don't add up."""
    with pytest.raises(SaldoInvariantViolationError):
        check_saldo_invariant(
            saldo_awal=Decimal("1000.00"),
            debet=Decimal("500.00"),
            kredit=Decimal("200.00"),
            saldo_akhir=Decimal("1200.00"),
        )


def test_pnl_computation_excludes_internal_transfers_and_non_pnl() -> None:
    """PnL excludes internal transfers and non-PnL groups."""
    ledger = [
        {
            "id": "tx1",
            "date": "2026-01-01",
            "account": "BNI",
            "direction": "in",
            "amount": 1000,
            "category": "Pendapatan Usaha (Penjualan Produk)",
            "group": "revenue",
            "description": "Penjualan Produk",
            "category_source": "rules",
            "confidence": 1.0,
            "evidence_ids": [],
            "bank_line_id": None,
        },
        {
            "id": "tx2",
            "date": "2026-01-02",
            "account": "BNI",
            "direction": "out",
            "amount": 500,
            "category": "Biaya-Operasional",
            "group": "opex",
            "description": "Biaya operasional",
            "category_source": "rules",
            "confidence": 1.0,
            "evidence_ids": [],
            "bank_line_id": None,
        },
        {
            "id": "tx3",
            "date": "2026-01-03",
            "account": "BNI",
            "direction": "out",
            "amount": 300,
            "category": "Transfer Antar Rekening",
            "group": "transfer",
            "description": "Transfer antar rekening",
            "category_source": "rules",
            "confidence": 1.0,
            "evidence_ids": [],
            "bank_line_id": None,
        },
        {
            "id": "tx4",
            "date": "2026-01-04",
            "account": "BNI",
            "direction": "out",
            "amount": 200,
            "category": "Pembelian Aset",
            "group": "capex",
            "description": "Pembelian aset",
            "category_source": "rules",
            "confidence": 1.0,
            "evidence_ids": [],
            "bank_line_id": None,
        },
    ]

    metrics = compute_pnl(ledger)
    assert metrics["revenue"] == 1000
    assert metrics["opex"] == 500
    assert metrics["net_profit"] == 500
    assert metrics["outside_pnl"] == {"transfer": -300, "capex": -200}
