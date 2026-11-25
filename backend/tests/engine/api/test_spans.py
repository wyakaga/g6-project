from __future__ import annotations

import sqlite3
from pathlib import Path

from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor

from app.observability.span_export import SqliteSpanExporter


def test_span_exporter_writes_rows(tmp_path: Path):
    path = tmp_path / "spans.db"
    provider = TracerProvider(resource=Resource.create({"service.name": "test"}))
    provider.add_span_processor(SimpleSpanProcessor(SqliteSpanExporter(path)))
    tracer = provider.get_tracer("test")
    with tracer.start_as_current_span(
        "load", attributes={"ctb.run_id": "run-1", "ctb.kind": "CHAIN"}
    ):
        with tracer.start_as_current_span(
            "llm",
            attributes={
                "ctb.run_id": "run-1",
                "ctb.kind": "LLM",
                "llm.model_name": "fake",
                "llm.token_count.prompt": 10,
                "llm.token_count.completion": 4,
            },
        ):
            pass
    provider.shutdown()

    with sqlite3.connect(path) as connection:
        connection.row_factory = sqlite3.Row
        found = [
            dict(row)
            for row in connection.execute("SELECT * FROM spans ORDER BY duration_ms")
        ]
    assert len(found) == 2
    assert found[0]["run_id"] == "run-1"
    assert found[1]["name"] == "load"
    assert found[0]["kind"] == "LLM"
