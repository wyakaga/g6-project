"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";

import { EmptyState, ErrorState, LoadingState, PageHeader, Panel, StatusBadge } from "@/components/ui";
import { api } from "@/lib/api";
import { persen, rupiah, tanggal } from "@/lib/format";
import type { Job, ReviewPayload } from "@/lib/types";

export default function ReviewPage() {
  const params = useParams<{ id: string }>();
  const [data, setData] = useState<ReviewPayload | null>(null);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [job, setJob] = useState<Job | null>(null);

  const load = useCallback(() => {
    if (!params.id) return;
    setLoading(true);
    api<ReviewPayload>(`/api/v1/closings/${params.id}/review`)
      .then((result) => {
        setData(result);
        setAnswers(
          Object.fromEntries(
            result.items
              .filter((item) => item.status === "pending")
              .map((item) => [item.id, item.suggestion]),
          ),
        );
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Gagal memuat antrean."))
      .finally(() => setLoading(false));
  }, [params.id]);

  useEffect(() => {
    load();
  }, [load]);
  useEffect(() => {
    if (!job || job.status === "done" || job.status === "failed") return;
    const timer = window.setInterval(() => {
      api<Job>(`/api/v1/jobs/${job.id}`)
        .then((next) => {
          setJob(next);
          if (next.status === "done") load();
        })
        .catch(() => undefined);
    }, 900);
    return () => window.clearInterval(timer);
  }, [job, load]);

  const pending = useMemo(() => data?.items.filter((item) => item.status === "pending") ?? [], [data]);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!data || !pending.length) return;
    setError(null);
    try {
      const response = await api<{ job: Job }>(`/api/v1/closings/${data.run_id}/review`, {
        method: "POST",
        body: JSON.stringify({ answers, remember: true }),
      });
      setJob(response.job);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal mengirim jawaban.");
    }
  }

  if (loading) return <main className="mx-auto max-w-7xl px-6 py-6"><LoadingState /></main>;
  if (error) return <main className="mx-auto max-w-7xl px-6 py-6"><ErrorState message={error} onRetry={load} /></main>;
  if (!data) return null;

  return (
    <main className="mx-auto max-w-7xl space-y-6 px-6 py-6">
      <PageHeader
        title={`Review ${data.period}`}
        subtitle="Jawaban PIC disimpan sebagai aturan kategori dan dipakai pada closing berikutnya."
        actions={
          <div className="flex items-center gap-3">
            <StatusBadge status={data.closing_status} />
            <Link href={`/closings/${data.run_id}`} className="text-xs font-medium text-accent-text">
              Detail closing
            </Link>
          </div>
        }
      />

      {!data.can_resume ? (
        <div className="rounded-card border border-amber/40 bg-amber/10 px-4 py-3 text-xs text-amber-text">
          Checkpoint untuk run ini tidak tersedia di server. Jalankan closing baru agar jawaban bisa
          melanjutkan graph.
        </div>
      ) : null}

      <form onSubmit={submit}>
        <Panel
          title={`${pending.length} item menunggu tinjauan`}
          subtitle="Pilih kategori yang benar; confidence di bawah ambang dikirim ke PIC"
          actions={
            pending.length ? (
              <button
                type="submit"
                disabled={!data.can_resume || !!job && job.status === "running"}
                className="rounded-control bg-accent-fill px-3 py-1.5 text-xs font-semibold text-canvas disabled:opacity-50"
              >
                {job?.status === "running" ? "Menyimpan..." : "Simpan jawaban"}
              </button>
            ) : null
          }
        >
          {pending.length ? (
            <div className="divide-y divide-border">
              {pending.map((item) => (
                <div key={item.id} className="grid gap-3 px-4 py-3 md:grid-cols-12 md:items-center">
                  <div className="md:col-span-5">
                    <p className="text-sm font-medium text-ink">{item.description}</p>
                    <p className="mt-0.5 text-[11px] text-text-secondary">
                      {tanggal(item.date)} · {item.account} · {item.direction === "in" ? "masuk" : "keluar"} ·{" "}
                      {rupiah(item.amount)}
                    </p>
                    <p className="mt-0.5 text-[11px] text-text-secondary">
                      saran {item.suggestion} · keyakinan {persen(item.confidence)}
                      {item.reason ? ` · ${item.reason}` : ""}
                    </p>
                  </div>
                  <div className="md:col-span-7">
                    <select
                      value={answers[item.id] ?? item.suggestion}
                      onChange={(event) =>
                        setAnswers((current) => ({ ...current, [item.id]: event.target.value }))
                      }
                      className="w-full rounded-control border border-border bg-surface-subtle px-3 py-2 text-sm text-ink"
                    >
                      {data.categories
                        .filter((category) => category.direction === "any" || category.direction === item.direction)
                        .map((category) => (
                          <option key={category.name} value={category.name}>
                            {category.name} · {category.group}
                          </option>
                        ))}
                    </select>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <EmptyState title="Antrean bersih" description="Tidak ada item yang menunggu jawaban." />
          )}
        </Panel>
      </form>

      {data.items.length > pending.length ? (
        <Panel title="Sudah dijawab">
          <ul className="divide-y divide-border text-xs">
            {data.items
              .filter((item) => item.status !== "pending")
              .map((item) => (
                <li key={item.id} className="flex items-center justify-between px-4 py-2">
                  <span className="text-text-secondary">{item.description}</span>
                  <span className="text-ink">{item.answered_category ?? item.suggestion}</span>
                </li>
              ))}
          </ul>
        </Panel>
      ) : null}
    </main>
  );
}
