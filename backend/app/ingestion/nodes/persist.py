from __future__ import annotations

from langgraph.runtime import Runtime

from ..context import IngestContext
from ..state import IngestState


def persist(state: IngestState, runtime: Runtime[IngestContext]) -> dict:
    store = runtime.context.store
    if store is None:
        return {}
    with runtime.context.px.tool("persist") as span:
        counts = store.save_run(state)
        for key, value in counts.items():
            span.set_attribute(f"ctb.{key}", value)
    return {}
