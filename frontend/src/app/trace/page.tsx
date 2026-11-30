"use client";

import { Fragment, useEffect, useState } from "react";

import {
  EmptyState,
  ErrorState,
  LoadingState,
  PageHeader,
  Panel,
  Stat,
} from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { angka, durasi, tanggal } from "@/lib/format";
import {
  costSourceLabel,
  type ClosingRow,
  type RunRow,
  type Span,
  type TraceResponse,
  type TraceRun,
} from "@/lib/types";

type Message = { role: string; content: string };

type EvalScenario = {
  id: string | null;
  category: string | null;
  question: string | null;
  score: number;
  faithfulness: number | null;
  answer_relevancy: number | null;
  hallucination: number | null;
  completeness: number | null;
};

type EvalLatest = {
  available: boolean;
  file?: string;
  created_at?: string;
  mode?: string;
  model_info?: { llm?: string; judge?: string; embedder?: string };
  overall?: {
    count?: number;
    faithfulness?: number;
    answer_relevancy?: number;
    hallucination?: number;
    completeness?: number;
    intent_accuracy?: number;
  };
  weakest?: EvalScenario[];
  scenarios?: number;
};

function messagesOf(span: Span): Message[] {
  const out: Message[] = [];
  for (let index = 0; index < 12; index += 1) {
    const content = span.attributes[`llm.input_messages.${index}.message.content`];
    if (typeof content !== "string") break;
    out.push({
      role: String(span.attributes[`llm.input_messages.${index}.message.role`] ?? "user"),
      content,
    });
  }
  if (out.length) return out;
  const raw = span.attributes["input.value"];
  if (typeof raw === "string" && raw.trim()) return [{ role: "input", content: raw }];
  return out;
}

function outputOf(span: Span): string | null {
  const message = span.attributes["llm.output_messages.0.message.content"];
  if (typeof message === "string" && message.trim()) return message;
  const raw = span.attributes["output.value"];
  return typeof raw === "string" && raw.trim() ? raw : null;
}

function SourceBadge({ source }: { source?: string }) {
  const phoenix = source === "phoenix";
  return (
    <span
      className={`rounded-full border px-1.5 py-0.5 text-[10px] ${
        phoenix
          ? "border-accent-text/40 text-accent-text"
          : "border-border text-text-secondary"
      }`}
    >
      {phoenix ? "phoenix" : "mirror"}
    </span>
  );
}

function SpanDetail({ span }: { span: Span }) {
  const messages = messagesOf(span);
  const output = outputOf(span);
  return (
    <div className="space-y-3 bg-surface-subtle/60 px-4 py-3 text-xs">
      <div className="flex flex-wrap items-center gap-3 text-[11px] text-text-secondary">
        <span className="tabular-nums">{span.span_id}</span>
        <span>trace {span.trace_id}</span>
        <SourceBadge source={span.source} />
        {typeof span.attributes["llm.model_name"] === "string" ? (
          <span className="font-medium text-ink">{String(span.attributes["llm.model_name"])}</span>
        ) : null}
        {span.attributes["ctb.cache_hit"] ? (
          <span className="text-amber-text">cache hit</span>
        ) : null}
      </div>
      {!messages.length && !output ? (
        <p className="text-text-secondary">
          Span ini tidak menyimpan teks prompt/output (node non-LLM tanpa input.value).
        </p>
      ) : null}
      {messages.map((message, index) => (
        <div key={`${span.span_id}-in-${index}`}>
          <p className="mb-1 text-[11px] font-medium text-text-secondary">
            {message.role}
          </p>
          <pre className="max-h-64 overflow-auto whitespace-pre-wrap break-words rounded-control border border-border bg-canvas p-2 font-sans text-[11px] text-ink">
            {message.content}
          </pre>
        </div>
      ))}
      {output ? (
        <div>
          <p className="mb-1 text-[11px] font-medium text-text-secondary">output</p>
          <pre className="max-h-64 overflow-auto whitespace-pre-wrap break-words rounded-control border border-border bg-canvas p-2 font-sans text-[11px] text-ink">
            {output}
          </pre>
        </div>
      ) : null}
    </div>
  );
}

export default function TracePage() {
  const [runs, setRuns] = useState<RunRow[]>([]);
  const [closingRuns, setClosingRuns] = useState<string[]>([]);
  const [traceRuns, setTraceRuns] = useState<TraceRun[]>([]);
  const [runId, setRunId] = useState<string>("");
  const [trace, setTrace] = useState<TraceResponse | null>(null);
  const [expanded, setExpanded] = useState<string | null>(null);
  const [evaluation, setEvaluation] = useState<EvalLatest | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    api<{ runs: RunRow[] }>("/api/v1/runs")
      .then((result) => {
        setRuns(result.runs);
        const first = result.runs[0];
        if (first) setRunId((current) => current || first.run_id);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Gagal memuat run."));
    api<{ closings: ClosingRow[] }>("/api/v1/closings")
      .then((result) => setClosingRuns(result.closings.map((row) => row.run_id)))
      .catch(() => undefined);
    api<{ runs: TraceRun[] }>("/api/v1/trace/runs")
      .then((result) => setTraceRuns(result.runs))
      .catch(() => undefined);
    api<EvalLatest>("/api/v1/eval/latest")
      .then(setEvaluation)
      .catch(() => undefined);
  }, []);

  useEffect(() => {
    if (!runId) return;
    setLoading(true);
    setError(null);
    setExpanded(null);
    api<TraceResponse>(`/api/v1/runs/${runId}/trace`)
      .then(setTrace)
      .catch((err) => {
        if (err instanceof ApiError && err.status === 404) {
          setTrace(null);
          setError(null);
        } else {
          setError(err instanceof Error ? err.message : "Gagal memuat trace.");
        }
      })
      .finally(() => setLoading(false));
  }, [runId]);

  const totals = trace?.totals;
  const known = new Set([
    ...runs.map((run) => run.run_id),
    ...closingRuns,
  ]);
  const chatRuns = traceRuns.filter((run) => !known.has(run.run_id));

  return (
    <main className="mx-auto max-w-7xl space-y-6 px-6 py-6">
      <PageHeader
        title="Trace"
        subtitle="Span OpenTelemetry per run: node graph, panggilan LLM, prompt/output, token, dan gate."
        actions={
          <select
            value={runId}
            onChange={(event) => setRunId(event.target.value)}
            className="rounded-control border border-border bg-surface px-3 py-2 text-sm text-ink"
            aria-label="Pilih run"
          >
            <option value="">Pilih run</option>
            {runs.length ? (
              <optgroup label="Ingestion">
                {runs.map((run) => (
                  <option key={run.run_id} value={run.run_id}>
                    {run.run_id}
                  </option>
                ))}
              </optgroup>
            ) : null}
            {closingRuns.length ? (
              <optgroup label="Closing">
                {closingRuns.map((id) => (
                  <option key={id} value={id}>
                    {id}
                  </option>
                ))}
              </optgroup>
            ) : null}
            {chatRuns.length ? (
              <optgroup label="Chat / lainnya">
                {chatRuns.map((run) => (
                  <option key={run.run_id} value={run.run_id}>
                    {run.run_id} ({run.spans} span)
                  </option>
                ))}
              </optgroup>
            ) : null}
          </select>
        }
      />

      {error ? <ErrorState message={error} /> : null}
      {loading ? <LoadingState /> : null}

      {totals ? (
        <div className="grid gap-3 md:grid-cols-4">
          <Stat label="Durasi" value={durasi(totals.duration_ms)} />
          <Stat
            label="LLM calls"
            value={
              totals.cache_hits
                ? `${angka(totals.llm_calls)} (${angka(totals.cache_hits)} cache)`
                : angka(totals.llm_calls)
            }
          />
          <Stat
            label="Token masuk / keluar"
            value={`${angka(totals.tokens_in)} / ${angka(totals.tokens_out)}`}
          />
          <Stat
            label="Biaya"
            value={totals.cost_usd === null ? "—" : `$${totals.cost_usd.toFixed(6)}`}
          />
          <div className="text-[11px] text-text-secondary md:col-span-4">
            {costSourceLabel(totals.cost_source)}
            {Object.entries(totals.cost_by_model ?? {}).map(([model, cost]) => (
              <span key={model} className="ml-3 tabular-nums">
                {model} ${cost.toFixed(4)}
              </span>
            ))}
            {trace?.sources ? (
              <span className="ml-3">
                span: {trace.sources.mirror} mirror
                {trace.sources.phoenix ? `, ${trace.sources.phoenix} phoenix` : ""}
                {trace.sources.read_from_phoenix
                  ? ` · Phoenix mengembalikan ${trace.sources.read_from_phoenix} span`
                  : " · Phoenix tidak aktif"}
              </span>
            ) : null}
          </div>
        </div>
      ) : null}

      {evaluation?.available ? (
        <Panel
          title="Skor evaluasi terakhir"
          subtitle={`${angka(evaluation.scenarios ?? 0)} skenario golden · ${evaluation.mode ?? "—"} · judge ${
            evaluation.model_info?.judge ?? "—"
          } · ${evaluation.created_at ? tanggal(evaluation.created_at, "long") : "—"}`}
        >
          <div className="grid gap-3 p-4 md:grid-cols-5">
            {[
              ["Faithfulness", evaluation.overall?.faithfulness],
              ["Answer relevancy", evaluation.overall?.answer_relevancy],
              ["Hallucination", evaluation.overall?.hallucination],
              ["Completeness", evaluation.overall?.completeness],
              ["Akurasi niat", evaluation.overall?.intent_accuracy],
            ].map(([label, value]) => (
              <div key={String(label)} className="rounded-control border border-border bg-surface-subtle px-3 py-2">
                <p className="text-[10px] uppercase tracking-wide text-text-secondary">{label}</p>
                <p className="mt-1 text-lg font-semibold tabular-nums text-ink">
                  {typeof value === "number"
                    ? label === "Akurasi niat"
                      ? `${Math.round(value * 100)}%`
                      : value.toFixed(4).replace(".", ",")
                    : "—"}
                </p>
              </div>
            ))}
          </div>
          {evaluation.weakest?.length ? (
            <div className="border-t border-border px-4 py-3">
              <p className="text-[10px] uppercase tracking-wide text-text-secondary">
                Skenario terendah
              </p>
              <ul className="mt-1.5 space-y-1">
                {evaluation.weakest.map((item) => (
                  <li key={item.id ?? item.question ?? "x"} className="flex items-start justify-between gap-3 text-[11px]">
                    <span className="min-w-0">
                      <span className="font-medium text-ink">{item.id}</span>
                      <span className="block truncate text-[10px] text-text-secondary">
                        {item.question}
                      </span>
                    </span>
                    <span className="flex-shrink-0 tabular-nums text-text-secondary">
                      faith {item.faithfulness ?? "—"} · relev {item.answer_relevancy ?? "—"} · halluc{" "}
                      {item.hallucination ?? "—"} · compl {item.completeness ?? "—"}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
        </Panel>
      ) : null}

      <Panel
        title="Span"
        subtitle={`${angka(trace?.spans.length ?? 0)} span · klik baris untuk melihat prompt dan output`}
      >
        {!trace?.spans.length ? (
          <EmptyState
            title="Belum ada span"
            description="Jalankan ingestion, closing, atau chat dengan span mirror aktif."
          />
        ) : (
          <div className="max-h-[720px] overflow-auto">
            <table className="w-full text-left text-xs">
              <thead className="sticky top-0 border-b border-border bg-surface-subtle text-text-secondary">
                <tr>
                  <th className="px-3 py-2 font-medium">Mulai</th>
                  <th className="px-3 py-2 font-medium">Kind</th>
                  <th className="px-3 py-2 font-medium">Nama</th>
                  <th className="px-3 py-2 font-medium">Sumber</th>
                  <th className="px-3 py-2 text-right font-medium">Durasi</th>
                  <th className="px-3 py-2 text-right font-medium">Token</th>
                  <th className="px-3 py-2 font-medium">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {trace.spans.map((span) => {
                  const open = expanded === span.span_id;
                  return (
                    <Fragment key={span.span_id}>
                      <tr
                        onClick={() => setExpanded(open ? null : span.span_id)}
                        className="cursor-pointer hover:bg-surface-subtle/60"
                      >
                        <td className="px-3 py-1.5 text-text-secondary">
                          {tanggal(span.started_at, "long")}
                        </td>
                        <td className="px-3 py-1.5">{span.kind}</td>
                        <td className="px-3 py-1.5 font-medium text-ink">
                          {span.name}
                        </td>
                        <td className="px-3 py-1.5">
                          <SourceBadge source={span.source} />
                        </td>
                        <td className="px-3 py-1.5 text-right tabular-nums">
                          {durasi(span.duration_ms)}
                        </td>
                        <td className="px-3 py-1.5 text-right tabular-nums">
                          {span.attributes["ctb.cache_hit"] ? (
                            <span className="rounded bg-surface-subtle px-1.5 py-0.5 text-[10px] text-text-secondary">
                              cache
                            </span>
                          ) : (
                            angka(
                              Number(span.attributes["llm.token_count.prompt"] ?? 0) +
                                Number(span.attributes["llm.token_count.completion"] ?? 0),
                            )
                          )}
                        </td>
                        <td className="px-3 py-1.5">{span.status}</td>
                      </tr>
                      {open ? (
                        <tr key={`${span.span_id}-detail`}>
                          <td colSpan={7} className="p-0">
                            <SpanDetail span={span} />
                          </td>
                        </tr>
                      ) : null}
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
    </main>
  );
}
