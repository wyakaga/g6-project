import hashlib

from app.api.v1.ctb.services import merge_trace_spans
from app.engine_settings import Settings
from app.observability.phoenix_read import (
    fetch_trace_spans,
    normalize_span,
    trace_id_hex,
)


def test_trace_id_matches_sha256_of_run_id():
    run_id = "chat_d35f2e93"
    assert trace_id_hex(run_id) == hashlib.sha256(run_id.encode()).hexdigest()[:32]
    assert len(trace_id_hex(run_id)) == 32


def test_fetch_returns_empty_when_phoenix_is_not_configured():
    assert fetch_trace_spans(Settings(phoenix_endpoint=""), "run_1") == []


def test_normalize_span_shapes_a_phoenix_payload():
    span = normalize_span(
        {
            "name": "query",
            "span_kind": "TOOL",
            "start_time": "2026-11-25T04:10:00.079316+00:00",
            "end_time": "2026-11-25T04:10:00.096719+00:00",
            "status_code": "OK",
            "context": {"trace_id": "a" * 32, "span_id": "b" * 16},
            "attributes": {"ctb.run_id": "run_1", "input.value": "{}"},
        },
        "run_1",
    )
    assert span["span_id"] == "b" * 16
    assert span["trace_id"] == "a" * 32
    assert span["kind"] == "TOOL"
    assert span["source"] == "phoenix"
    assert span["duration_ms"] == 17.403


def test_merge_prefers_phoenix_for_truncated_prompt_text():
    local = [
        {
            "span_id": "span_a",
            "started_at": "2026-11-25T04:10:00+00:00",
            "kind": "LLM",
            "attributes": {"input.value": "abc ... [500 chars truncated]"},
        }
    ]
    remote = [
        {
            "span_id": "span_a",
            "started_at": "2026-11-25T04:10:00+00:00",
            "kind": "LLM",
            "attributes": {"input.value": "abc lengkap"},
            "source": "phoenix",
        }
    ]
    merged = merge_trace_spans(local, remote)
    assert merged[0]["attributes"]["input.value"] == "abc lengkap"
    assert merged[0]["source"] == "phoenix"


def test_merge_keeps_local_attributes_and_adds_phoenix_only_spans():
    local = [
        {
            "span_id": "span_a",
            "started_at": "2026-11-25T04:10:00+00:00",
            "attributes": {"input.value": "lokal"},
        }
    ]
    remote = [
        {
            "span_id": "span_a",
            "started_at": "2026-11-25T04:10:00+00:00",
            "attributes": {"input.value": "phoenix"},
            "source": "phoenix",
        },
        {
            "span_id": "span_b",
            "started_at": "2026-11-25T04:10:01+00:00",
            "attributes": {"output.value": "hanya di phoenix"},
            "source": "phoenix",
        },
    ]
    merged = merge_trace_spans(local, remote)
    assert [span["span_id"] for span in merged] == ["span_a", "span_b"]
    assert merged[0]["attributes"]["input.value"] == "lokal"
    assert merged[1]["source"] == "phoenix"
