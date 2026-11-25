from __future__ import annotations

import uuid
from collections.abc import Callable

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from app.ingestion.store import IngestStore
from app.judgment.jev_client import Judge
from app.llm.client import LlmClient
from app.observability.tracing import Phoenix

from .context import ClosingContext
from .graph import build_graph
from app.ledger.repository import (
    answer_review_items,
    close_pending_review_items,
    close_period_review_items,
    save_review_items,
)
from .state import ClosingState

NodeCallback = Callable[[str, dict], None]


def new_closing_id(period: str) -> str:
    return f"close_{period}_{uuid.uuid4().hex[:6]}"


def pending_review(result: dict) -> list[dict]:
    interrupts = result.get("__interrupt__") or []
    return [item for i in interrupts for item in (i.value or {}).get("items", [])]


def invoke_graph(
    graph,
    payload,
    config: dict,
    context: ClosingContext,
    on_node: NodeCallback | None = None,
) -> dict:
    if on_node is None:
        return graph.invoke(payload, config=config, context=context)
    interrupts: list = []
    for chunk in graph.stream(
        payload, config=config, context=context, stream_mode="updates"
    ):
        for node, update in chunk.items():
            if node == "__interrupt__":
                interrupts.append(update)
            else:
                on_node(node, update)
    state = dict(graph.get_state(config).values)
    if interrupts:
        state["__interrupt__"] = interrupts[-1]
    return state


def run_closing(
    period: str,
    *,
    px: Phoenix,
    store: IngestStore,
    llm: LlmClient | None = None,
    checkpointer=None,
    run_id: str | None = None,
    packet_dir: str = "data/packets",
    auto_accept_review: bool = False,
    on_node: NodeCallback | None = None,
    judge: Judge | None = None,
) -> ClosingState:
    run_id = run_id or new_closing_id(period)
    graph = build_graph(checkpointer=checkpointer or InMemorySaver())
    context = ClosingContext(
        px=px,
        store=store,
        llm=llm,
        packet_dir=packet_dir,
        auto_accept_review=auto_accept_review,
        judge=judge,
    )
    with px.run(run_id, flow="closing", period=period):
        out = invoke_graph(
            graph,
            {"run_id": run_id, "period": period},
            {"configurable": {"thread_id": run_id}},
            context,
            on_node,
        )
    items = pending_review(out)
    if items:
        save_review_items(store, run_id, period, items)
    else:
        close_pending_review_items(store, run_id)
        close_period_review_items(store, period)
    return out


def answer_review(
    run_id: str,
    answers: dict[str, str],
    *,
    px: Phoenix,
    store: IngestStore,
    checkpointer,
    llm: LlmClient | None = None,
    packet_dir: str = "data/packets",
    on_node: NodeCallback | None = None,
    judge: Judge | None = None,
) -> ClosingState:
    graph = build_graph(checkpointer=checkpointer)
    config = {"configurable": {"thread_id": run_id}}
    snapshot = graph.get_state(config)
    if not snapshot.values:
        raise ValueError(f"no checkpoint found for closing {run_id}")
    period = snapshot.values["period"]
    context = ClosingContext(
        px=px, store=store, llm=llm, packet_dir=packet_dir, judge=judge
    )
    with px.run(run_id, flow="closing", period=period, resumed=True):
        out = invoke_graph(graph, Command(resume=answers), config, context, on_node)
    items = pending_review(out)
    if items:
        save_review_items(store, run_id, period, items)
    answer_review_items(store, run_id, answers)
    if not items:
        close_pending_review_items(store, run_id)
        close_period_review_items(store, period)
    return out
