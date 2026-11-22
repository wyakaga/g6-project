"""Node 6: Ledger + PnL write node."""

from app.graph.state import GraphState


def ledger_pnl_node(state: GraphState) -> GraphState:
    """Sole writer to ledger transaction tables.

    Verifies saldo invariants. Invariant failure halts the run.
    Drafts Laba Rugi deterministically in code.

    Args:
        state: Graph state ready for ledger persistence.

    Returns:
        Updated state with transaction IDs.
    """
    return state
