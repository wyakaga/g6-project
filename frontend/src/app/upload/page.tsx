"use client";

import { useEffect, useRef, useState } from "react";

import { EmptyState, PageHeader, Panel, ProgressBar, StatusBadge } from "@/components/ui";
import { api } from "@/lib/api";
import { angka, periode, tanggal } from "@/lib/format";
import type { Job, RunRow } from "@/lib/types";

const STAGE_LABELS: Record<string, string> = {
  intake: "Menerima berkas",
  parse_mutation: "Ekstraksi mutasi bank",
  parse_cash_report: "Ekstraksi cash report",
  read_receipt: "Membaca nota",
  parse_policy: "Membaca SOP / Q&A",
  embed_policy: "Embedding SOP",
  compile_wiki: "Kompilasi wiki SOP",
  validate: "Validasi angka",
  persist: "Menyimpan ke database",
};

export default function UploadPage() {
  const [files, setFiles] = useState<File[]>([]);
  const [period, setPeriod] = useState("");
  const [ocr, setOcr] = useState(true);
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [runs, setRuns] = useState<RunRow[]>([]);
  const [submitting, setSubmitting] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    api<{ periods: string[]; today: string }>("/api/v1/periods")
      .then((result) => setPeriod(result.periods[0] ?? result.today))
      .catch(() => undefined);
    loadRuns();
  }, []);

  function loadRuns() {
    api<{ runs: RunRow[] }>("/api/v1/runs")
      .then((result) => setRuns(result.runs))
      .catch(() => undefined);
  }

  useEffect(() => {
    if (!job || job.status === "done" || job.status === "failed") return;
    const timer = window.setInterval(() => {
      api<Job>(`/api/v1/jobs/${job.id}`)
        .then((next) => {
          setJob(next);
          if (next.status === "done" || next.status === "failed") loadRuns();
        })
        .catch(() => undefined);
    }, 800);
    return () => window.clearInterval(timer);
  }, [job]);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!files.length || !period) return;
    setSubmitting(true);
    setError(null);
    const body = new FormData();
    body.append("period", period);
    body.append("ocr", String(ocr));
    files.forEach((file) => body.append("files", file));
    try {
      const response = await api<{ job: Job; run_id: string }>("/api/v1/ingest", {
        method: "POST",
        body,
      });
      setJob(response.job);
      setFiles([]);
      if (inputRef.current) inputRef.current.value = "";
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal memulai ingestion.");
    } finally {
      setSubmitting(false);
    }
  }

  const stages = job?.plan ?? [];

  return (
    <main className="mx-auto max-w-7xl space-y-6 px-6 py-6">
      <PageHeader
        title="Upload"
        subtitle="Unggah mutasi bank, cash report, foto nota, dan SOP. Periode dipakai untuk memilih sheet dan mempartisi ledger."
      />

      <div className="grid gap-6 xl:grid-cols-12">
        <Panel title="Berkas baru" className="xl:col-span-7">
          <form onSubmit={submit} className="space-y-4 p-4">
            <div>
              <label className="text-xs font-medium text-ink" htmlFor="period">
                Periode
              </label>
              <input
                id="period"
                type="month"
                value={period}
                onChange={(event) => setPeriod(event.target.value)}
                className="mt-1 w-full rounded-control border border-border bg-surface-subtle px-3 py-2 text-sm text-ink"
                required
              />
              <p className="mt-1 text-[11px] text-text-secondary">
                Cash report multi-bulan memakai periode ini untuk memilih sheet. SOP dan Q&amp;A
                tidak terpengaruh.
              </p>
            </div>

            <div
              onClick={() => inputRef.current?.click()}
              className="cursor-pointer rounded-card border border-dashed border-border bg-surface-subtle px-4 py-8 text-center hover:border-accent"
            >
              <p className="text-sm font-medium text-ink">
                {files.length ? `${files.length} berkas dipilih` : "Klik untuk memilih berkas"}
              </p>
              <p className="mt-1 text-[11px] text-text-secondary">
                PDF mutasi, XLSX cash report, JPG/PNG nota, PDF SOP, DOCX Q&amp;A.
              </p>
              <input
                ref={inputRef}
                type="file"
                multiple
                className="hidden"
                onChange={(event) => setFiles(Array.from(event.target.files ?? []))}
              />
            </div>

            {files.length ? (
              <ul className="max-h-32 space-y-1 overflow-y-auto text-xs text-text-secondary">
                {files.map((file) => (
                  <li key={`${file.name}-${file.size}`}>
                    {file.name} · {angka(file.size)} byte
                  </li>
                ))}
              </ul>
            ) : null}

            <label className="flex items-start gap-2 text-xs text-ink">
              <input
                type="checkbox"
                checked={ocr}
                onChange={(event) => setOcr(event.target.checked)}
                className="mt-0.5"
              />
              <span>
                Baca dengan OCR
                <span className="mt-0.5 block text-[11px] text-text-secondary">
                  OCR lebih lambat dan hanya diperlukan untuk PDF scan atau foto. Matikan kalau
                  semua PDF sudah punya text layer.
                </span>
              </span>
            </label>

            {error ? <p className="text-xs text-rust-text">{error}</p> : null}

            <button
              type="submit"
              disabled={!files.length || !period || submitting || job?.status === "running"}
              className="rounded-control bg-accent-fill px-4 py-2 text-sm font-semibold text-canvas disabled:opacity-50"
            >
              {submitting ? "Mengunggah..." : "Mulai ingestion"}
            </button>
          </form>
        </Panel>

        <Panel title="Progress" subtitle="Checkpoint per tahap, bukan animasi" className="xl:col-span-5">
          {job ? (
            <div className="space-y-4 p-4">
              <div className="flex items-center justify-between text-xs">
                <span className="font-medium text-ink">{job.kind}</span>
                <StatusBadge status={job.status} />
              </div>
              <ProgressBar
                percent={job.progress.percent}
                tone={job.status === "failed" ? "rust" : "accent"}
              />
              <p className="text-[11px] text-text-secondary">
                {job.progress.done} / {job.progress.total} tahap · {job.progress.percent}%
              </p>
              <ul className="space-y-1 text-xs">
                {stages.map((stage) => {
                  const done = job.nodes.some((node) => node.name === stage);
                  const active =
                    job.status === "running" &&
                    !done &&
                    !job.nodes.some((node) =>
                      stages.slice(stages.indexOf(stage) + 1).includes(node.name),
                    );
                  return (
                    <li key={stage} className="flex items-center gap-2">
                      <span
                        className={`inline-block h-2 w-2 rounded-full ${
                          done ? "bg-accent-fill" : active ? "bg-amber" : "bg-surface-subtle"
                        }`}
                      />
                      <span className={done ? "text-ink" : "text-text-secondary"}>
                        {STAGE_LABELS[stage] ?? stage}
                      </span>
                    </li>
                  );
                })}
              </ul>
              {job.error ? <p className="text-xs text-rust-text">{job.error}</p> : null}
              {job.result ? (
                <div className="rounded-control border border-border bg-surface-subtle p-3 text-[11px] text-text-secondary">
                  {Object.entries(job.result).map(([key, value]) => (
                    <p key={key}>
                      {key}: <span className="text-ink">{String(value)}</span>
                    </p>
                  ))}
                </div>
              ) : null}
            </div>
          ) : (
            <EmptyState
              title="Belum ada proses"
              description="Mulai upload untuk melihat checkpoint intake, ekstraksi, embedding, validasi, dan simpan."
            />
          )}
        </Panel>
      </div>

      <Panel title="Riwayat ingestion" subtitle="Semua periode">
        {runs.length ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-border text-text-secondary">
                <tr>
                  <th className="px-4 py-2 font-medium">Run</th>
                  <th className="px-4 py-2 font-medium">Periode</th>
                  <th className="px-4 py-2 font-medium">Selesai</th>
                  <th className="px-4 py-2 text-right font-medium">Dokumen</th>
                  <th className="px-4 py-2 text-right font-medium">Baru</th>
                  <th className="px-4 py-2 text-right font-medium">Issue</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {runs.map((run) => (
                  <tr key={run.run_id}>
                    <td className="px-4 py-2 font-medium text-ink">{run.run_id}</td>
                    <td className="px-4 py-2">{periode(run.period)}</td>
                    <td className="px-4 py-2">{tanggal(run.finished_at, "long")}</td>
                    <td className="px-4 py-2 text-right tabular-nums">{run.n_documents}</td>
                    <td className="px-4 py-2 text-right tabular-nums">{run.n_new_documents}</td>
                    <td className="px-4 py-2 text-right tabular-nums">{run.n_issues}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <EmptyState title="Belum ada riwayat" description="Run pertama akan muncul di sini." />
        )}
      </Panel>
    </main>
  );
}
