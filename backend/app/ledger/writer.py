"""Sole transaction table writer enforcing invariants."""

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.ledger.invariants import check_saldo_invariant
from app.ledger.models import Transaction


async def write_transaction(
    session: AsyncSession,
    tx_data: dict[str, Any],
    previous_saldo: Any = None,
) -> Transaction:
    """Sole writer for ledger transactions.

    Enforces that debet/kredit/saldo invariants hold before persistence.

    Args:
        session: Active database session.
        tx_data: Validated transaction field dictionary.
        previous_saldo: Prior running balance if available.

    Returns:
        Persisted Transaction entity.

    Raises:
        ValueError: If the saldo invariant is violated.
    """
    if previous_saldo is not None:
        check_saldo_invariant(
            saldo_awal=previous_saldo,
            debet=tx_data.get("debet", 0),
            kredit=tx_data.get("kredit", 0),
            saldo_akhir=tx_data.get("saldo", 0),
        )

    tx = Transaction(**tx_data)
    session.add(tx)
    await session.flush()
    return tx
