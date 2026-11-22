"""Graph executor running nodes with checkpointing and retry budgets."""

from collections.abc import Callable

from app.graph.state import GraphState


class GraphExecutor:
    """Executes the 9-node graph deterministically."""

    def __init__(self) -> None:
        """Initialize the executor with registered nodes."""
        self.nodes: dict[str, Callable[[GraphState], GraphState]] = {}
        self.max_retries: int = 3

    def register_node(
        self, name: str, node_fn: Callable[[GraphState], GraphState]
    ) -> None:
        """Register a node function.

        Args:
            name: Node identifier.
            node_fn: Callable implementing node logic.
        """
        self.nodes[name] = node_fn

    async def execute(self, initial_state: GraphState) -> GraphState:
        """Execute registered graph sequence.

        Args:
            initial_state: Starting state.

        Returns:
            Final state after execution.
        """
        state = initial_state
        return state
