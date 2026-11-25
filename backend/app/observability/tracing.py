from __future__ import annotations
import hashlib
import json
from contextlib import contextmanager
from contextvars import ContextVar
from opentelemetry import context as otel_context
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SimpleSpanProcessor
from opentelemetry.sdk.trace.id_generator import RandomIdGenerator
from opentelemetry.trace.status import Status, StatusCode

from app.observability.span_export import SqliteSpanExporter, TableSpanExporter


MAX_TRACE_CHARS = 20000
HIDDEN_ATTRS = {"ctb.kind", "ctb.run_id"}

_RUN_ID: ContextVar[str | None] = ContextVar("ctb_run_id", default=None)


def trace_text(value) -> str:
    text = (
        value
        if isinstance(value, str)
        else json.dumps(value, ensure_ascii=False, default=str)
    )
    if len(text) > MAX_TRACE_CHARS:
        return (
            text[:MAX_TRACE_CHARS]
            + f"... [{len(text) - MAX_TRACE_CHARS} chars truncated]"
        )
    return text


def message_text(content) -> str:
    if isinstance(content, str):
        return content
    parts = []
    for part in content or []:
        if part.get("type") == "text":
            parts.append(part.get("text", ""))
        elif part.get("type") == "image_url":
            url = (part.get("image_url") or {}).get("url", "")
            parts.append(
                f"[image {url.split(';')[0].removeprefix('data:')}, {len(url) * 3 // 4} bytes]"
            )
    return "\n".join(parts)


def record_llm_input(span, messages: list[dict], **params) -> None:
    clean = [
        {"role": m.get("role", "user"), "content": message_text(m.get("content"))}
        for m in messages
    ]
    for index, message in enumerate(clean):
        span.set_attribute(f"llm.input_messages.{index}.message.role", message["role"])
        span.set_attribute(
            f"llm.input_messages.{index}.message.content",
            trace_text(message["content"]),
        )
    span.set_attribute("input.value", trace_text(clean))
    span.set_attribute("input.mime_type", "application/json")
    if params:
        span.set_attribute("llm.invocation_parameters", trace_text(params))


def record_llm_output(span, text: str, mime: str = "text/plain") -> None:
    span.set_attribute("llm.output_messages.0.message.role", "assistant")
    span.set_attribute("llm.output_messages.0.message.content", trace_text(text))
    span.set_attribute("output.value", trace_text(text))
    span.set_attribute("output.mime_type", mime)


def record_io(span, inputs: dict, outputs: dict) -> None:
    if inputs:
        span.set_attribute("input.value", trace_text(inputs))
        span.set_attribute("input.mime_type", "application/json")
    if outputs:
        span.set_attribute("output.value", trace_text(outputs))
        span.set_attribute("output.mime_type", "application/json")


def ctb_values(attributes, skip=()) -> dict:
    return {
        k.removeprefix("ctb."): v
        for k, v in dict(attributes or {}).items()
        if k.startswith("ctb.") and k not in HIDDEN_ATTRS and k not in skip
    }


_NEXT_TRACE_ID: ContextVar[int | None] = ContextVar("ctb_next_trace_id", default=None)


def trace_id_for(run_id: str) -> int:
    """Trace ID deterministik dari run_id (run_id sama -> trace sama)."""
    return int(hashlib.sha256(run_id.encode()).hexdigest()[:32], 16)


class _RunIdGenerator(RandomIdGenerator):
    """Pakai trace ID dari run_id saat membuka root span sebuah run, selain itu acak.

    Tidak perlu parent palsu, jadi root span benar-benar tanpa parent dan
    muncul di tab Traces Phoenix.
    """

    def generate_trace_id(self) -> int:
        tid = _NEXT_TRACE_ID.get()
        if tid is None:
            return super().generate_trace_id()
        _NEXT_TRACE_ID.set(None)
        return tid


class Phoenix:
    def __init__(
        self,
        endpoint: str = "http://127.0.0.1:6006/v1/traces",
        service: str = "close-the-books",
        batch: bool = True,
        headers: dict[str, str] | None = None,
        spans_path: str | None = None,
        span_store=None,
    ):
        self.endpoint = endpoint
        self.service = service
        self.batch = batch
        self.headers = headers
        self.spans_path = spans_path
        self.span_store = span_store

        self._provider = TracerProvider(
            resource=Resource.create(
                {
                    "service.name": self.service,
                    **(
                        {"openinference.project.name": self.headers["x-project-name"]}
                        if self.headers and self.headers.get("x-project-name")
                        else {}
                    ),
                }
            ),
            id_generator=_RunIdGenerator(),
        )
        if self.endpoint:
            exporter = OTLPSpanExporter(
                endpoint=self.endpoint, headers=self.headers, timeout=5
            )
            if self.batch:
                self._provider.add_span_processor(BatchSpanProcessor(exporter))
            else:
                self._provider.add_span_processor(SimpleSpanProcessor(exporter))
        if spans_path:
            self._provider.add_span_processor(
                SimpleSpanProcessor(SqliteSpanExporter(spans_path))
            )
        if span_store is not None:
            self._provider.add_span_processor(
                SimpleSpanProcessor(TableSpanExporter(span_store))
            )

        self._tracer = self._provider.get_tracer(service)

    @property
    def tracer_provider(self) -> TracerProvider:
        """Oper ke auto-instrumentor, mis.
        ``LangChainInstrumentor().instrument(tracer_provider=px.tracer_provider)``.
        """
        return self._provider

    @property
    def run_id(self) -> str | None:
        return _RUN_ID.get()

    @contextmanager
    def run(self, run_id: str, name: str = "close-the-books", **attrs):
        run_tok = _RUN_ID.set(run_id)
        tid_tok = _NEXT_TRACE_ID.set(trace_id_for(run_id))
        try:
            # Context kosong -> root span baru tanpa parent; trace ID diambil generator.
            attributes = self._attrs("CHAIN", **attrs)
            with self._tracer.start_as_current_span(
                name,
                context=otel_context.Context(),
                attributes=attributes,
            ) as span:
                yield span
                self._record_chain_io(span, attributes)
        finally:
            _NEXT_TRACE_ID.reset(tid_tok)
            _RUN_ID.reset(run_tok)

    @contextmanager
    def _span(self, name: str, kind: str, **attrs):
        attributes = self._attrs(kind, **attrs)
        with self._tracer.start_as_current_span(name, attributes=attributes) as span:
            try:
                yield span
            except Exception as e:
                span.set_attribute("ctb.error_class", type(e).__name__)
                span.set_attribute("output.value", f"{type(e).__name__}: {e}"[:2000])
                span.set_status(Status(StatusCode.ERROR, type(e).__name__))
                raise
            if kind != "LLM":
                self._record_chain_io(span, attributes)

    @staticmethod
    def _record_chain_io(span, attributes: dict) -> None:
        if "input.value" in dict(getattr(span, "attributes", None) or {}):
            return
        inputs = ctb_values(attributes)
        outputs = ctb_values(getattr(span, "attributes", None), skip=attributes)
        record_io(span, inputs, outputs)

    def node(self, name: str, **attrs):
        return self._span(name, "CHAIN", **attrs)

    def tool(self, name: str, **attrs):
        return self._span(name, "TOOL", **attrs)

    def gate(self, name: str, passed: bool, **attrs):
        return self._span(name, "GUARDRAIL", passed=passed, **attrs)

    def llm(
        self,
        name: str,
        model: str,
        tokens_in: int,
        tokens_cached: int,
        tokens_out: int,
        **attrs,
    ):
        return self._span(
            name,
            "LLM",
            _model=model,
            _tokens=(tokens_in, tokens_cached, tokens_out),
            **attrs,
        )

    def llm_call(self, name: str, model: str, **attrs):
        return self._span(name, "LLM", **{"llm.model_name": model}, **attrs)

    def _attrs(self, kind: str, **kw) -> dict:
        a: dict = {
            "openinference.span.kind": kind,
            "ctb.kind": kind.lower(),
        }

        run_id = _RUN_ID.get()
        if run_id:
            a["ctb.run_id"] = run_id

        model = kw.pop("_model", None)
        tokens = kw.pop("_tokens", None)

        if model and tokens:
            tokens_in, tokens_cached, tokens_out = tokens
            a.update(
                {
                    "llm.model_name": model,
                    "llm.token_count.prompt": tokens_in,
                    "llm.token_count.prompt_details.cache_read": tokens_cached,
                    "llm.token_count.completion": tokens_out,
                    "llm.token_count.total": tokens_in + tokens_out,
                }
            )

        for k, v in kw.items():
            if v is None:
                continue
            a[k if "." in k else f"ctb.{k}"] = v
        return a

    def shutdown(self):
        self._provider.shutdown()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.shutdown()
