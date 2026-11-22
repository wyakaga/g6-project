"""Node 3: Jev typed judgment engine."""

from app.graph.state import GraphState


def judgment_node(state: GraphState) -> GraphState:
    """Call Jev (fallback Clef) for category selection and duplicate detection.

    Never computes numbers and never writes narrative.

    Args:
        state: Graph state with normalized_rows.

    Returns:
        Updated state with judgments.
    """
    return state
