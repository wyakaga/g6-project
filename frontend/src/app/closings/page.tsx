"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { EmptyState, LoadingState, PageHeader, Panel, ProgressBar, StatusBadge } from "@/components/ui";
import { api } from "@/lib/api";
import { periode, rupiah, tanggal } from "@/lib/format";
import type { ClosingRow, Job } from "@/lib/types";

export default function ClosingsPage() {
  const [rows, setRows] = useState<ClosingRow[]>([]);
  const [period, setPeriod] = useState("");
  const [autoAccept, setAutoAccept] = useState(false);
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  function load() {
    setLoading(true);
    api<{ closings: ClosingRow[] }>("/api/v1/closings")
      .then((result) => setRows(result.closings))
      .catch((err) => setError(err instanceof Error ? err.message : "Gagal memuat closing."))
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    load();
    api<{ periods: string[]; today: string }>("/api/v1/periods")
      .then((result) => setPeriod(result.periods[0] ?? result.today))
      .catch(() => undefined);
  }, []);

  useEffect(() => {
    if (!job || job.status === "done" || job.status === "failed") return;
    const timer = window.setInterval(() => {
      api<Job>(`/api/v1/jobs/${job.id}`)
        .then((next) => {
          setJob(next);
          if (next.status === "done" || next.status === "failed") load();
        })
        .catch(() => undefined);
    }, 900);
    return () => window.clearInterval(timer);
  }, [job]);

  async function start(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      const response = await api<{ job: Job }>("/api/v1/closings", {
        method: "POST",
        body: JSON.stringify({ period, auto_accept: autoAccept }),
      });
      setJob(response.job);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal memulai closing.");
    }
  }

  return (
    <main className="mx-auto max-w-7xl space-y-6 px-6 py-6">
      <PageHeader
        title="Closing"
        subtitle="Jalankan closing bulanan, pantau keputusan PIC, dan buka ledger hasilnya."
      />

      <div className="grid gap-6 xl:grid-cols-12">
        <Panel title="Closing baru" className="xl:col-span-5">
          <form onSubmit={start} className="space-y-3 p-4">
            <label className="block text-xs font-medium text-ink" htmlFor="period">
              Periode
            </label>
            <input
              id="period"
              type="month"
              value={period}
              onChange={(event) => setPeriod(event.target.value)}
              className="w-full rounded-control border border-border bg-surface-subtle px-3 py-2 text-sm text-ink"
              required
            />
            <label className="flex items-center gap-2 text-xs text-ink">
              <input
                type="checkbox"
                checked={autoAccept}
                onChange={(event) => setAutoAccept(event.target.checked)}
              />
              Terima otomatis item low-confidence
            </label>
            <button
              type="submit"
              disabled={!period || job?.status === "running"}
              className="rounded-control bg-accent-fill px-4 py-2 text-sm font-semibold text-canvas disabled:opacity-50"
            >
              {job?.status === "running" ? "Menjalankan..." : "Mulai closing"}
            </button>
            {error ? <p className="text-xs text-rust-text">{error}</p> : null}
          </form>
        </Panel>

        <Panel title="Progress closing" className="xl:col-span-7">
          {job ? (
            <div className="space-y-3 p-4">
              <div className="flex items-center justify-between text-xs">
                <span className="font-medium text-ink">{job.kind}</span>
                <StatusBadge status={job.status} />
              </div>
              <ProgressBar percent={job.progress.percent} tone={job.status === "failed" ? "rust" : "accent"} />
              <p className="text-[11px] text-text-secondary">
                {job.progress.done}/{job.progress.total} tahap · {job.progress.percent}%
              </p>
              <div className="flex flex-wrap gap-2 text-[11px]">
                {job.nodes.map((node) => (
                  <span key={`${node.name}-${node.at}`} className="rounded-control border border-border bg-surface-subtle px-2 py-1 text-text-secondary">
                    {node.name}
                  </span>
                ))}
              </div>
              {job.error ? <p className="text-xs text-rust-text">{job.error}</p> : null}
              {job.result ? (
                <Link
                  href={`/closings/${String(job.result.run_id ?? "")}`}
                  className="text-xs font-medium text-accent-text"
                >
                  Buka hasil closing
                </Link>
              ) : null}
            </div>
          ) : (
            <EmptyState title="Belum ada proses" description="Pilih periode lalu jalankan closing." />
          )}
        </Panel>
      </div>

      <Panel title="Riwayat closing">
        {loading ? <LoadingState /> : null}
        {!loading && !rows.length ? (
          <EmptyState title="Belum ada closing" description="Closing pertama akan muncul di sini." />
        ) : null}
        {rows.length ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-border text-text-secondary">
                <tr>
                  <th className="px-4 py-2 font-medium">Run</th>
                  <th className="px-4 py-2 font-medium">Periode</th>
                  <th className="px-4 py-2 font-medium">Status</th>
                  <th className="px-4 py-2 text-right font-medium">Laba bersih</th>
                  <th className="px-4 py-2 text-right font-medium">Review</th>
                  <th className="px-4 py-2 font-medium">Selesai</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {rows.map((row) => (
                  <tr key={row.run_id}>
                    <td className="px-4 py-2">
                      <Link href={`/closings/${row.run_id}`} className="font-medium text-ink hover:text-accent-text">
                        {row.run_id}
                      </Link>
                    </td>
                    <td className="px-4 py-2">{periode(row.period)}</td>
                    <td className="px-4 py-2"><StatusBadge status={row.status} /></td>
                    <td className={`px-4 py-2 text-right tabular-nums ${(row.net_profit ?? 0) < 0 ? "text-rust-text" : "text-ink"}`}>
                      {rupiah(row.net_profit)}
                    </td>
                    <td className="px-4 py-2 text-right tabular-nums">{row.pending_review}</td>
                    <td className="px-4 py-2">{tanggal(row.finished_at, "long")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
      </Panel>
    </main>
  );
}
