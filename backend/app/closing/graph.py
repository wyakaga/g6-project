from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from .context import ClosingContext
from .nodes.audit import audit
from .nodes.categorize import categorize
from .nodes.ledger import invariants_passed, ledger
from .nodes.load import load
from .nodes.reconcile import reconcile
from .nodes.report import report
from .nodes.review import review
from .state import ClosingState


def build_graph(checkpointer=None):
    g = StateGraph(ClosingState, context_schema=ClosingContext)
    g.add_node("load", load)
    g.add_node("reconcile", reconcile)
    g.add_node("categorize", categorize)
    g.add_node("review", review)
    g.add_node("ledger", ledger)
    g.add_node("report", report)
    g.add_node("audit", audit)

    g.add_edge(START, "load")
    g.add_edge("load", "reconcile")
    g.add_edge("reconcile", "categorize")
    g.add_edge("categorize", "review")
    g.add_edge("review", "ledger")
    g.add_conditional_edges(
        "ledger", invariants_passed, {"report": "report", "audit": "audit"}
    )
    g.add_edge("report", "audit")
    g.add_edge("audit", END)
    return g.compile(checkpointer=checkpointer)
