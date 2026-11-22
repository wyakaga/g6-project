"""Graph edge transitions and routing rules."""

from app.graph.state import GraphState


def should_route_to_pic(state: GraphState) -> bool:
    """Check if any items require human PIC review.

    Args:
        state: Current graph state.

    Returns:
        True if pic_queue contains items.
    """
    return len(state.pic_queue) > 0


def has_critical_errors(state: GraphState) -> bool:
    """Check if execution must halt due to invariant violations.

    Args:
        state: Current graph state.

    Returns:
        True if errors list is non-empty.
    """
    return len(state.errors) > 0
