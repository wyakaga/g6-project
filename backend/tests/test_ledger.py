"""Tests for ledger domain logic and invariants."""

from decimal import Decimal

import pytest

from app.ledger.invariants import (
    SaldoInvariantViolationError,
    check_saldo_invariant,
)
from app.ledger.models import Transaction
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
    """PnL must exclude internal transfers and non-PnL transactions."""
    tx1 = Transaction(
        account="BNI",
        description="Penjualan Produk",
        category="Bahan Baku",
        debet=Decimal("1000.00"),
        kredit=Decimal("0.00"),
        saldo=Decimal("1000.00"),
        is_pnl_item=True,
        is_internal_transfer=False,
    )
    tx2 = Transaction(
        account="BNI",
        description="Transfer Antar Rekening",
        category="Biaya-Operasional",
        debet=Decimal("0.00"),
        kredit=Decimal("500.00"),
        saldo=Decimal("500.00"),
        is_pnl_item=True,
        is_internal_transfer=True,  # Excluded!
    )
    tx3 = Transaction(
        account="BNI",
        description="Prive Pemilik",
        category="Biaya-Operasional",
        debet=Decimal("0.00"),
        kredit=Decimal("200.00"),
        saldo=Decimal("300.00"),
        is_pnl_item=False,  # Excluded!
        is_internal_transfer=False,
    )
    tx4 = Transaction(
        account="BNI",
        description="Pembelian Bahan Baku",
        category="Bahan Baku",
        debet=Decimal("0.00"),
        kredit=Decimal("400.00"),
        saldo=Decimal("600.00"),
        is_pnl_item=True,
        is_internal_transfer=False,
    )

    metrics, source_ids = compute_pnl([tx1, tx2, tx3, tx4])
    assert metrics["penjualan"] == Decimal("1000.00")
    assert metrics["hpp"] == Decimal("400.00")
    assert metrics["laba_kotor"] == Decimal("600.00")
    assert metrics["laba_bersih"] == Decimal("600.00")
    assert len(source_ids) == 2
