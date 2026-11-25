from __future__ import annotations

from collections import Counter

import pytest
from langgraph.checkpoint.sqlite import SqliteSaver

from app.ingestion.runner import collect_inputs, resume_ingestion, run_ingestion
from app.ingestion.store import IngestStore


class FlakyStore(IngestStore):
    def __init__(self, path) -> None:
        super().__init__(path)
        self.failures_left = 1

    def save_run(self, state):
        if self.failures_left:
            self.failures_left -= 1
            raise RuntimeError("disk full")
        return super().save_run(state)


def span_names(px) -> Counter:
    return Counter(name for name, _ in px.spans)


def test_resume_reruns_only_the_failed_node(px, dataset, tmp_path):
    checkpoints = str(tmp_path / "checkpoints.db")
    with FlakyStore(tmp_path / "ctb.db") as store:
        with SqliteSaver.from_conn_string(checkpoints) as checkpointer:
            with pytest.raises(RuntimeError, match="disk full"):
                run_ingestion(
                    collect_inputs([dataset]),
                    "2026-01",
                    px=px,
                    store=store,
                    checkpointer=checkpointer,
                    run_id="run-1",
                )
        assert store.connection.execute("SELECT COUNT(*) FROM runs").fetchone()[0] == 0
        before = span_names(px)

        with SqliteSaver.from_conn_string(checkpoints) as checkpointer:
            out = resume_ingestion(
                "run-1", px=px, store=store, checkpointer=checkpointer
            )
        ran_on_resume = span_names(px) - before

        assert ran_on_resume["persist"] == 1
        for node in (
            "intake",
            "parse_mutation",
            "parse_cash_report",
            "read_receipt",
            "parse_policy",
            "embed_policy",
            "validate",
        ):
            assert ran_on_resume[node] == 0
        assert len(out["documents"]) == 7
        assert store.connection.execute("SELECT COUNT(*) FROM runs").fetchone()[0] == 1
        assert (
            store.connection.execute("SELECT COUNT(*) FROM bank_lines").fetchone()[0]
            == 3
        )

        before = span_names(px)
        with SqliteSaver.from_conn_string(checkpoints) as checkpointer:
            finished = resume_ingestion(
                "run-1", px=px, store=store, checkpointer=checkpointer
            )
        assert span_names(px) == before
        assert finished["run_id"] == "run-1"


def test_resume_unknown_run(px, tmp_path):
    with SqliteSaver.from_conn_string(str(tmp_path / "checkpoints.db")) as checkpointer:
        with pytest.raises(ValueError, match="no checkpoint"):
            resume_ingestion("missing", px=px, checkpointer=checkpointer)
