"""Pure functional PnL computation from verified ledger transactions."""

from decimal import Decimal

from app.ledger.models import Transaction


def compute_pnl(
    transactions: list[Transaction],
) -> tuple[dict[str, Decimal], list[str]]:
    """Compute monthly profit and loss figures strictly from code.

    Enforces that non-PnL items (is_pnl_item=False) and internal transfers
    (is_internal_transfer=True) never reduce or contribute to net profit.

    Args:
        transactions: List of ledger transaction records.

    Returns:
        Tuple of (pnl_metrics_dict, source_tx_ids).
    """
    penjualan = Decimal("0.00")
    hpp = Decimal("0.00")
    beban_operasional = Decimal("0.00")
    source_ids: list[str] = []

    for tx in transactions:
        if tx.is_internal_transfer or not tx.is_pnl_item:
            continue

        source_ids.append(str(tx.id))

        if tx.debet > Decimal("0.00"):
            penjualan += tx.debet

        if tx.kredit > Decimal("0.00"):
            if "Bahan Baku" in tx.category:
                hpp += tx.kredit
            else:
                beban_operasional += tx.kredit

    laba_kotor = penjualan - hpp
    laba_bersih = laba_kotor - beban_operasional

    return {
        "penjualan": penjualan,
        "hpp": hpp,
        "laba_kotor": laba_kotor,
        "beban_operasional": beban_operasional,
        "laba_bersih": laba_bersih,
    }, source_ids
