"use client";

import { useEffect, useState } from "react";

import { EmptyState, ErrorState, LoadingState, PageHeader, Panel, Stat } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { angka, durasi, tanggal } from "@/lib/format";
import { costSourceLabel, type ClosingRow, type RunRow, type TraceResponse } from "@/lib/types";

export default function TracePage() {
  const [runs, setRuns] = useState<RunRow[]>([]);
  const [closingRuns, setClosingRuns] = useState<string[]>([]);
  const [runId, setRunId] = useState<string>("");
  const [trace, setTrace] = useState<TraceResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    api<{ runs: RunRow[] }>("/api/v1/runs")
      .then((result) => {
        setRuns(result.runs);
        const first = result.runs[0];
        if (first) setRunId(first.run_id);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Gagal memuat run."));
    api<{ closings: ClosingRow[] }>("/api/v1/closings")
      .then((result) => setClosingRuns(result.closings.map((row) => row.run_id)))
      .catch(() => undefined);
  }, []);

  useEffect(() => {
    if (!runId) return;
    setLoading(true);
    setError(null);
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

  return (
    <main className="mx-auto max-w-7xl space-y-6 px-6 py-6">
      <PageHeader
        title="Trace"
        subtitle="Span OpenTelemetry per run: node graph, panggilan LLM, token, dan gate."
        actions={
          <select
            value={runId}
            onChange={(event) => setRunId(event.target.value)}
            className="rounded-control border border-border bg-surface px-3 py-2 text-sm text-ink"
            aria-label="Pilih run"
          >
            <option value="">Pilih run</option>
            {runs.map((run) => (
              <option key={run.run_id} value={run.run_id}>
                {run.run_id}
              </option>
            ))}
            {closingRuns.map((id) => (
              <option key={id} value={id}>
                {id}
              </option>
            ))}
          </select>
        }
      />

      {error ? <ErrorState message={error} /> : null}
      {loading ? <LoadingState /> : null}

      {totals ? (
        <div className="grid gap-3 md:grid-cols-4">
          <Stat label="Durasi" value={durasi(totals.duration_ms)} />
          <Stat label="LLM calls" value={angka(totals.llm_calls)} />
          <Stat label="Token masuk / keluar" value={`${angka(totals.tokens_in)} / ${angka(totals.tokens_out)}`} />
          <Stat label="Biaya" value={totals.cost_usd === null ? "—" : `$${totals.cost_usd.toFixed(6)}`} />
          <div className="text-[11px] text-text-secondary md:col-span-4">
            {costSourceLabel(totals.cost_source)}
            {Object.entries(totals.cost_by_model ?? {}).map(([model, cost]) => (
              <span key={model} className="ml-3 font-mono">
                {model} ${cost.toFixed(4)}
              </span>
            ))}
          </div>
        </div>
      ) : null}

      <Panel title="Span" subtitle={`${angka(trace?.spans.length ?? 0)} span`}>
        {!trace?.spans.length ? (
          <EmptyState
            title="Belum ada span"
            description="Jalankan ingestion atau closing dengan Phoenix/SQLite span mirror aktif."
          />
        ) : (
          <div className="max-h-[620px] overflow-auto">
            <table className="w-full text-left text-xs">
              <thead className="sticky top-0 border-b border-border bg-surface-subtle text-text-secondary">
                <tr>
                  <th className="px-3 py-2 font-medium">Mulai</th>
                  <th className="px-3 py-2 font-medium">Kind</th>
                  <th className="px-3 py-2 font-medium">Nama</th>
                  <th className="px-3 py-2 text-right font-medium">Durasi</th>
                  <th className="px-3 py-2 text-right font-medium">Token</th>
                  <th className="px-3 py-2 font-medium">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {trace.spans.map((span) => (
                  <tr key={span.span_id}>
                    <td className="px-3 py-1.5 text-text-secondary">{tanggal(span.started_at, "long")}</td>
                    <td className="px-3 py-1.5">{span.kind}</td>
                    <td className="px-3 py-1.5 font-medium text-ink">{span.name}</td>
                    <td className="px-3 py-1.5 text-right tabular-nums">{durasi(span.duration_ms)}</td>
                    <td className="px-3 py-1.5 text-right tabular-nums">
                      {angka(
                        Number(span.attributes["llm.token_count.prompt"] ?? 0) +
                          Number(span.attributes["llm.token_count.completion"] ?? 0),
                      )}
                    </td>
                    <td className="px-3 py-1.5">{span.status}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
    </main>
  );
}
