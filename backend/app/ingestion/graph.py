from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from .context import IngestContext
from .nodes.compile_wiki import compile_wiki
from .nodes.embed_policy import embed_policy
from .nodes.intake import intake_node
from .nodes.parse_cash_report import parse_cash_report
from .nodes.parse_mutation import parse_mutation
from .nodes.parse_policy import parse_policy
from .nodes.persist import persist
from .nodes.read_receipt import read_receipt
from .nodes.validate import validate
from .state import IngestState

PARSERS = ("parse_mutation", "parse_cash_report", "read_receipt", "parse_policy")


def build_graph(checkpointer=None):
    g = StateGraph(IngestState, context_schema=IngestContext)

    g.add_node("intake", intake_node)
    g.add_node("parse_mutation", parse_mutation)
    g.add_node("parse_cash_report", parse_cash_report)
    g.add_node("read_receipt", read_receipt)
    g.add_node("parse_policy", parse_policy)
    g.add_node("embed_policy", embed_policy)
    g.add_node("compile_wiki", compile_wiki)
    g.add_node("validate", validate)
    g.add_node("persist", persist)

    g.add_edge(START, "intake")
    for parser in PARSERS:
        g.add_edge("intake", parser)
    g.add_edge("parse_policy", "embed_policy")
    g.add_edge("parse_policy", "compile_wiki")
    g.add_edge(
        [
            "parse_mutation",
            "parse_cash_report",
            "read_receipt",
            "embed_policy",
            "compile_wiki",
        ],
        "validate",
    )
    g.add_edge("validate", "persist")
    g.add_edge("persist", END)

    return g.compile(checkpointer=checkpointer)
