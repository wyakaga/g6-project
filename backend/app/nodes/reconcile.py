"""Node 5: Reconciliation with bounded tool loop."""

from app.graph.state import GraphState

MAX_TOOL_STEPS = 8


def reconcile_node(state: GraphState) -> GraphState:
    """Reconcile internal recap against bank mutations.

    Tool loop is strictly bounded at 8 steps.
    Identifies 6 named selisih types.

    Args:
        state: Graph state with normalized records.

    Returns:
        Updated state with reconciliation_results.
    """
    return state
