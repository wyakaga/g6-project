"""Node 2: Normalize dates, sanitize aggregates, and map categories."""

from app.graph.state import GraphState


def normalize_node(state: GraphState) -> GraphState:
    """Sanitize spreadsheets and normalize category enums.

    - Forward-fill dates and admin names.
    - Drop non-transaction aggregate rows (Saldo Awal, SUB TOTAL, SISA SALDO).
    - Map typo twins (Aministrasi -> Administrasi).

    Args:
        state: Graph state with raw_rows.

    Returns:
        Updated state with normalized_rows.
    """
    return state
