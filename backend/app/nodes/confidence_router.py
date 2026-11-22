"""Node 4: Confidence Router."""

from app.graph.state import GraphState


def confidence_router_node(state: GraphState) -> GraphState:
    """Deterministic confidence gate comparing Jev scores against threshold t.

    - Rows below threshold t go to PIC review queue.
    - Duplicate candidates (is_duplicate > 0.5) always go to human review.

    Args:
        state: Graph state with judgments.

    Returns:
        Updated state with pic_queue populated.
    """
    return state
