"""Deterministic financial invariant checks."""

from decimal import Decimal


class SaldoInvariantViolationError(ValueError):
    """Raised when saldo awal +/- mutasi does not match saldo akhir."""


def check_saldo_invariant(
    saldo_awal: Decimal | float | int,
    debet: Decimal | float | int,
    kredit: Decimal | float | int,
    saldo_akhir: Decimal | float | int,
    tolerance: Decimal = Decimal("0.01"),
) -> bool:
    """Verify saldo invariant: saldo_awal + debet - kredit == saldo_akhir.

    In the company Cash Report SOP:
    Debet is cash_in (+), Kredit is cash_out (-).

    Args:
        saldo_awal: Initial balance.
        debet: Cash in amount.
        kredit: Cash out amount.
        saldo_akhir: Ending balance after mutation.
        tolerance: Allowed decimal difference for floating approximations.

    Returns:
        True if the invariant holds within tolerance.

    Raises:
        SaldoInvariantViolationError: If the invariant fails.
    """
    s_awal = Decimal(str(saldo_awal))
    d = Decimal(str(debet))
    k = Decimal(str(kredit))
    s_akhir = Decimal(str(saldo_akhir))

    expected = s_awal + d - k
    diff = abs(expected - s_akhir)

    if diff > tolerance:
        msg = (
            f"Saldo invariant failed: saldo awal ({s_awal}) + debet ({d}) "
            f"- kredit ({k}) = {expected}, but found saldo akhir {s_akhir} "
            f"(diff: {diff})"
        )
        raise SaldoInvariantViolationError(msg)

    return True
