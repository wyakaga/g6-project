"""Transaction endpoints stub."""

from typing import Any

from fastapi import APIRouter

router = APIRouter()


@router.get("/")
async def list_transactions() -> dict[str, Any]:
    """List ledger transactions.

    Returns:
        Paginated ledger transactions and count.
    """
    return {"items": [], "total": 0}
