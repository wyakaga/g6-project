from __future__ import annotations

import uuid
from collections.abc import Callable, Iterable
from pathlib import Path

from app.domain import RawInput, Source
from app.rag.embedder import Embedder
from app.llm.client import LlmClient
from app.observability.tracing import Phoenix

from .context import IngestContext
from .graph import build_graph
from .ocr import OcrEngine
from .state import IngestState
from .store import IngestStore

NodeCallback = Callable[[str, dict], None]


def collect_inputs(
    paths: Iterable[str | Path], source: Source = "upload"
) -> list[RawInput]:
    inputs: list[RawInput] = []
    for path in paths:
        p = Path(path)
        files = sorted(f for f in p.rglob("*") if f.is_file()) if p.is_dir() else [p]
        inputs += [RawInput(source=source, path=str(f)) for f in files]
    return inputs


def new_run_id(period: str) -> str:
    return f"ingest_{period}_{uuid.uuid4().hex[:6]}"


def resume_ingestion(
    run_id: str,
    *,
    px: Phoenix,
    checkpointer,
    ocr: OcrEngine | None = None,
    store: IngestStore | None = None,
    llm: LlmClient | None = None,
    embedder: Embedder | None = None,
    wiki_dir: str = "",
) -> IngestState:
    graph = build_graph(checkpointer=checkpointer)
    config = {"configurable": {"thread_id": run_id}}
    snapshot = graph.get_state(config)
    if not snapshot.values:
        raise ValueError(f"no checkpoint found for run {run_id}")
    if not snapshot.next:
        return snapshot.values
    context = IngestContext(
        px=px,
        ocr=ocr,
        store=store,
        llm=llm,
        embedder=embedder,
        wiki_dir=wiki_dir,
    )
    with px.run(
        run_id, flow="ingestion", period=snapshot.values["period"], resumed=True
    ):
        return graph.invoke(None, config=config, context=context)


def run_ingestion(
    inputs: list[RawInput],
    period: str,
    *,
    px: Phoenix,
    ocr: OcrEngine | None = None,
    store: IngestStore | None = None,
    llm: LlmClient | None = None,
    embedder: Embedder | None = None,
    wiki_dir: str = "",
    checkpointer=None,
    run_id: str | None = None,
    on_node: NodeCallback | None = None,
) -> IngestState:
    run_id = run_id or new_run_id(period)
    graph = build_graph(checkpointer=checkpointer)
    config = {"configurable": {"thread_id": run_id}}
    context = IngestContext(
        px=px,
        ocr=ocr,
        store=store,
        llm=llm,
        embedder=embedder,
        wiki_dir=wiki_dir,
    )
    with px.run(run_id, flow="ingestion", period=period):
        if on_node is None:
            return graph.invoke(
                {"run_id": run_id, "period": period, "inputs": inputs},
                config=config,
                context=context,
            )
        for chunk in graph.stream(
            {"run_id": run_id, "period": period, "inputs": inputs},
            config=config,
            context=context,
            stream_mode="updates",
        ):
            for node, update in chunk.items():
                on_node(node, update)
        return dict(graph.get_state(config).values)
