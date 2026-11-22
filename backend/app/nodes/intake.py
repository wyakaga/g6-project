"""Node 1: Intake xlsx and bank mutation PDFs."""

from app.graph.state import GraphState


def intake_node(state: GraphState) -> GraphState:
    """Ingest Cash Report xlsx and bank mutation PDFs.

    Args:
        state: Graph state with file_path.

    Returns:
        Updated state with raw_rows.
    """
    return state
