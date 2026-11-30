"use client";

import { useCallback, useEffect, useState } from "react";

import {
  EmptyState,
  ErrorState,
  LoadingState,
  PageHeader,
  Panel,
  ProgressBar,
  Stat,
} from "@/components/ui";
import { api } from "@/lib/api";
import { angka, durasi, persen, tanggal, waktu } from "@/lib/format";
import {
  costSourceLabel,
  type ObservabilityDay,
  type ObservabilitySummary,
} from "@/lib/types";

function usd(value: number | null | undefined, digits = 4): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  if (value === 0) return "$0";
  return `$${value.toFixed(digits)}`;
}

function DayRow({ day, max }: { day: ObservabilityDay; max: number }) {
  const percent = max > 0 ? (day.calls / max) * 100 : 0;
  return (
    <li className="px-4 py-2">
      <div className="flex items-baseline justify-between gap-3 text-xs">
        <span className="font-medium text-ink">{tanggal(day.date, "long")}</span>
        <span className="tabular-nums text-text-secondary">
          {angka(day.calls)} panggilan · {angka(day.tokens_in + day.tokens_out)} token
        </span>
      </div>
      <div className="mt-1.5">
        <ProgressBar percent={percent} />
      </div>
      <p className="mt-1 text-[10px] tabular-nums text-text-secondary">
        masuk {angka(day.tokens_in)} · keluar {angka(day.tokens_out)}
      </p>
    </li>
  );
}

export default function ObservabilityPage() {
  const [summary, setSummary] = useState<ObservabilitySummary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    api<ObservabilitySummary>("/api/v1/observability/summary")
      .then(setSummary)
      .catch((err) =>
        setError(err instanceof Error ? err.message : "Gagal memuat ringkasan observability."),
      )
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const latency = summary?.latency_ms;
  const dailyMax = Math.max(0, ...(summary?.daily ?? []).map((day) => day.calls));
  const totalQuestions = summary?.questions.total ?? 0;

  return (
    <main className="mx-auto max-w-7xl space-y-6 px-6 py-6">
      <PageHeader
        title="Observability"
        subtitle="Ringkasan pemakaian LLM dari span mirror: trace, panggilan, token, biaya, latensi, cache, error, dan pertanyaan tersering di chat Loka."
        actions={
          <button
            type="button"
            onClick={load}
            className="rounded-control border border-border bg-surface px-3 py-2 text-sm font-medium text-ink hover:bg-surface-subtle"
          >
            Muat ulang
          </button>
        }
      />

      {error ? <ErrorState message={error} onRetry={load} /> : null}
      {loading && !summary ? <LoadingState label="Memuat ringkasan LLM..." /> : null}

      {summary ? (
        <>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <Stat
              label="Trace"
              value={angka(summary.traces)}
              hint={`${angka(summary.runs)} run · ${angka(summary.spans)} span`}
            />
            <Stat
              label="Panggilan LLM"
              value={angka(summary.llm_calls)}
              hint={`${angka(summary.cache_hits)} dari cache${
                summary.cache_hit_rate !== null
                  ? ` (${persen(summary.cache_hit_rate)})`
                  : ""
              }`}
            />
            <Stat
              label="Token masuk / keluar"
              value={`${angka(summary.tokens_in)} / ${angka(summary.tokens_out)}`}
              hint={`${angka(summary.tokens_cached)} token prompt dari cache`}
            />
            <Stat
              label="Biaya"
              value={usd(summary.cost_usd)}
              hint={costSourceLabel(summary.cost_source)}
            />
            <Stat
              label="Latensi rata-rata"
              value={durasi(latency?.avg)}
              hint={`p95 ${durasi(latency?.p95)}`}
            />
            <Stat
              label="Latensi maksimum"
              value={durasi(latency?.max)}
              hint="satu panggilan LLM terlama"
            />
            <Stat
              label="Span error"
              value={angka(summary.errors)}
              hint="status error atau failed"
              tone={summary.errors > 0 ? "negative" : "positive"}
            />
            <Stat
              label="Cache hit"
              value={angka(summary.cache_hits)}
              hint={
                summary.cache_hit_rate !== null
                  ? `${persen(summary.cache_hit_rate)} panggilan dilayani cache`
                  : "belum ada panggilan LLM"
              }
            />
          </div>

          {summary.error_spans.length ? (
            <Panel
              title="Span terakhir yang gagal"
              subtitle="Periksa node ini lebih dulu saat angka error naik"
            >
              <ul className="divide-y divide-border text-xs">
                {summary.error_spans.map((span, index) => (
                  <li
                    key={`${span.name}-${span.started_at}-${index}`}
                    className="flex flex-wrap items-baseline justify-between gap-2 px-4 py-2"
                  >
                    <span className="font-medium text-rust-text">
                      {span.name ?? "—"}
                      <span className="ml-2 tabular-nums text-[10px] text-text-secondary">
                        {span.kind ?? ""} · {span.run_id ?? "tanpa run"}
                      </span>
                    </span>
                    <span className="tabular-nums text-[11px] text-text-secondary">
                      {waktu(span.started_at)} · {span.status ?? "—"}
                    </span>
                  </li>
                ))}
              </ul>
            </Panel>
          ) : null}

          <div className="grid gap-6 lg:grid-cols-2">
            <Panel
              title="Pertanyaan tersering"
              subtitle={`${angka(totalQuestions)} pertanyaan pengguna · ${angka(
                summary.questions.unique,
              )} unik · 10 teratas`}
            >
              {summary.questions.top.length ? (
                <ol className="divide-y divide-border text-xs">
                  {summary.questions.top.map((item, index) => (
                    <li
                      key={item.question}
                      className="flex items-start gap-3 px-4 py-2"
                    >
                      <span className="mt-0.5 inline-flex h-5 w-5 flex-shrink-0 items-center justify-center rounded-full bg-surface-subtle text-[10px] font-semibold tabular-nums text-text-secondary">
                        {index + 1}
                      </span>
                      <span className="min-w-0 flex-1 text-ink">{item.question}</span>
                      <span className="flex-shrink-0 rounded-control border border-border bg-surface-subtle px-2 py-0.5 text-[10px] font-medium tabular-nums text-text-secondary">
                        {angka(item.count)}×
                      </span>
                    </li>
                  ))}
                </ol>
              ) : (
                <EmptyState
                  title="Belum ada pertanyaan"
                  description="Pertanyaan pengguna akan muncul di sini setelah chat Loka dipakai."
                />
              )}
            </Panel>

            <Panel
              title={`Panggilan LLM ${summary.window_days} hari terakhir`}
              subtitle="Jumlah panggilan per hari (WIB) dengan total token"
            >
              {summary.daily.length ? (
                <ul className="divide-y divide-border">
                  {summary.daily.map((day) => (
                    <DayRow key={day.date} day={day} max={dailyMax} />
                  ))}
                </ul>
              ) : (
                <EmptyState title="Belum ada data harian" />
              )}
              <div className="border-t border-border px-4 py-2 text-[11px] text-text-secondary">
                Terakhir dihitung {waktu(summary.generated_at)}
              </div>
            </Panel>
          </div>

          <Panel
            title="Pemakaian per model"
            subtitle={`${angka(summary.models.length)} model tercatat di span LLM`}
          >
            {summary.models.length ? (
              <div className="overflow-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-border bg-surface-subtle text-text-secondary">
                    <tr>
                      <th className="px-4 py-2 font-medium">Model</th>
                      <th className="px-4 py-2 text-right font-medium">Panggilan</th>
                      <th className="px-4 py-2 text-right font-medium">Token masuk</th>
                      <th className="px-4 py-2 text-right font-medium">Cache</th>
                      <th className="px-4 py-2 text-right font-medium">Token keluar</th>
                      <th className="px-4 py-2 text-right font-medium">Biaya</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {summary.models.map((model) => (
                      <tr key={model.model}>
                        <td className="px-4 py-2 font-medium text-ink">{model.model}</td>
                        <td className="px-4 py-2 text-right tabular-nums">
                          {angka(model.calls)}
                        </td>
                        <td className="px-4 py-2 text-right tabular-nums">
                          {angka(model.tokens_in)}
                        </td>
                        <td className="px-4 py-2 text-right tabular-nums text-text-secondary">
                          {angka(model.tokens_cached)}
                        </td>
                        <td className="px-4 py-2 text-right tabular-nums">
                          {angka(model.tokens_out)}
                        </td>
                        <td className="px-4 py-2 text-right tabular-nums">
                          {usd(model.cost_usd, 5)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <EmptyState
                title="Belum ada panggilan LLM"
                description="Jalankan ingestion, closing, atau chat untuk mengisi span."
              />
            )}
            <div className="border-t border-border px-4 py-2 text-[11px] text-text-secondary">
              {costSourceLabel(summary.cost_source)}
            </div>
          </Panel>
        </>
      ) : null}
    </main>
  );
}
