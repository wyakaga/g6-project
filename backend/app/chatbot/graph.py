from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from .context import ChatContext
from .nodes.cari import cari
from .nodes.catat import catat, lainnya
from .nodes.classify import classify, route
from .nodes.hitung import hitung
from .state import ChatState


def build_graph(checkpointer=None):
    g = StateGraph(ChatState, context_schema=ChatContext)
    g.add_node("classify", classify)
    g.add_node("hitung", hitung)
    g.add_node("cari", cari)
    g.add_node("catat", catat)
    g.add_node("lainnya", lainnya)
    g.add_edge(START, "classify")
    g.add_conditional_edges("classify", route, {"hitung": "hitung", "cari": "cari", "catat": "catat",
                                                "lainnya": "lainnya"})
    for node in ("hitung", "cari", "catat", "lainnya"):
        g.add_edge(node, END)
    return g.compile(checkpointer=checkpointer)
