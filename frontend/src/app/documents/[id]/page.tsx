"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

import { EmptyState, ErrorState, LoadingState, PageHeader, Panel } from "@/components/ui";
import { api } from "@/lib/api";
import { angka, rupiah, tanggal } from "@/lib/format";
import type { DocumentDetail } from "@/lib/types";

const API_BASE = (process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

export default function DocumentDetailPage() {
  const params = useParams<{ id: string }>();
  const [data, setData] = useState<DocumentDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!params.id) return;
    setLoading(true);
    api<DocumentDetail>(`/api/v1/documents/${params.id}`)
      .then(setData)
      .catch((err) => setError(err instanceof Error ? err.message : "Gagal memuat dokumen."))
      .finally(() => setLoading(false));
  }, [params.id]);

  if (loading) return <main className="mx-auto max-w-7xl px-6 py-6"><LoadingState /></main>;
  if (error) return <main className="mx-auto max-w-7xl px-6 py-6"><ErrorState message={error} /></main>;
  if (!data) return null;

  const doc = data.document;
  const isPdf = doc.mime.includes("pdf");

  return (
    <main className="mx-auto max-w-7xl space-y-6 px-6 py-6">
      <PageHeader
        title={doc.name}
        subtitle={`${doc.doc_type} · ${doc.mime} · ${doc.hash}`}
        actions={
          <Link href="/documents" className="text-xs font-medium text-accent-text">
            Kembali ke Documents
          </Link>
        }
      />

      <div className="grid gap-6 xl:grid-cols-12">
        <div className="space-y-6 xl:col-span-5">
          <Panel title="Metadata">
            <dl className="grid grid-cols-2 gap-3 p-4 text-xs">
              {[
                ["Tipe", doc.doc_type],
                ["Rekening", doc.account ?? "—"],
                ["Sumber", doc.source],
                ["Periode", doc.last_period ?? "—"],
                ["Run terakhir", doc.last_run_id],
                ["Terakhir dilihat", tanggal(doc.last_seen_at, "long")],
                ["Bank lines", angka(doc.n_bank_lines)],
                ["Book entries", angka(doc.n_book_entries)],
                ["Nota", angka(doc.n_evidences)],
                ["Issue", angka(doc.issue_count)],
              ].map(([label, value]) => (
                <div key={label}>
                  <dt className="text-text-secondary">{label}</dt>
                  <dd className="mt-0.5 text-ink">{value}</dd>
                </div>
              ))}
            </dl>
          </Panel>

          <Panel title="Issue" subtitle="Parser mencatat masalah tanpa menghentikan batch">
            {data.issues.length ? (
              <ul className="divide-y divide-border text-xs">
                {data.issues.map((issue, index) => (
                  <li key={`${issue.code}-${index}`} className="px-4 py-2">
                    <p className="font-medium text-rust-text">{issue.code}</p>
                    <p className="mt-0.5 text-text-secondary">{issue.message}</p>
                  </li>
                ))}
              </ul>
            ) : (
              <EmptyState title="Tidak ada issue" description="Berkas ini bersih." />
            )}
          </Panel>

          {data.statement_summary ? (
            <Panel title="Ringkasan statement">
              <dl className="grid grid-cols-2 gap-3 p-4 text-xs">
                <div>
                  <dt className="text-text-secondary">Saldo awal</dt>
                  <dd className="tabular-nums text-ink">{rupiah(data.statement_summary.opening_balance)}</dd>
                </div>
                <div>
                  <dt className="text-text-secondary">Saldo akhir</dt>
                  <dd className="tabular-nums text-ink">{rupiah(data.statement_summary.closing_balance)}</dd>
                </div>
                <div>
                  <dt className="text-text-secondary">Total masuk</dt>
                  <dd className="tabular-nums text-accent-text">{rupiah(data.statement_summary.total_in)}</dd>
                </div>
                <div>
                  <dt className="text-text-secondary">Total keluar</dt>
                  <dd className="tabular-nums text-rust-text">{rupiah(data.statement_summary.total_out)}</dd>
                </div>
              </dl>
            </Panel>
          ) : null}
        </div>

        <div className="space-y-6 xl:col-span-7">
          {isPdf && doc.path ? (
            <Panel title="Pratinjau PDF">
              <iframe
                src={`${API_BASE}/api/v1/documents/${doc.id}/file`}
                className="h-[520px] w-full rounded-b-card bg-surface-subtle"
                title={doc.name}
              />
            </Panel>
          ) : null}

          {data.policy ? (
            <Panel title={`SOP: ${data.policy.title}`} subtitle={`${data.policy.images_described}/${data.policy.images_found} gambar dijelaskan`}>
              <pre className="max-h-80 overflow-auto whitespace-pre-wrap p-4 text-xs leading-relaxed text-ink">
                {data.policy.markdown}
              </pre>
            </Panel>
          ) : null}

          <Panel title="Baris bank" subtitle={`${angka(data.bank_lines.length)} baris`}>
            {data.bank_lines.length ? (
              <div className="max-h-80 overflow-auto">
                <table className="w-full text-left text-xs">
                  <thead className="sticky top-0 border-b border-border bg-surface-subtle text-text-secondary">
                    <tr>
                      <th className="px-3 py-2 font-medium">Tanggal</th>
                      <th className="px-3 py-2 font-medium">Uraian</th>
                      <th className="px-3 py-2 text-right font-medium">Nominal</th>
                      <th className="px-3 py-2 text-right font-medium">Saldo</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {data.bank_lines.map((line) => (
                      <tr key={line.id}>
                        <td className="px-3 py-1.5">{tanggal(line.posted_at)}</td>
                        <td className="max-w-[260px] truncate px-3 py-1.5">{line.description}</td>
                        <td className={`px-3 py-1.5 text-right tabular-nums ${line.direction === "in" ? "text-accent-text" : "text-rust-text"}`}>
                          {rupiah(line.amount)}
                        </td>
                        <td className="px-3 py-1.5 text-right tabular-nums">{rupiah(line.balance)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <EmptyState title="Tidak ada baris bank" description="Berkas ini bukan mutasi bank." />
            )}
          </Panel>

          <Panel title="Baris cash report" subtitle={`${angka(data.book_entries.length)} baris`}>
            {data.book_entries.length ? (
              <div className="max-h-80 overflow-auto">
                <table className="w-full text-left text-xs">
                  <thead className="sticky top-0 border-b border-border bg-surface-subtle text-text-secondary">
                    <tr>
                      <th className="px-3 py-2 font-medium">Tanggal</th>
                      <th className="px-3 py-2 font-medium">Uraian</th>
                      <th className="px-3 py-2 font-medium">Kategori</th>
                      <th className="px-3 py-2 text-right font-medium">Nominal</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {data.book_entries.map((entry) => (
                      <tr key={entry.id}>
                        <td className="px-3 py-1.5">{tanggal(entry.date)}</td>
                        <td className="max-w-[220px] truncate px-3 py-1.5">{entry.description}</td>
                        <td className="px-3 py-1.5">{entry.category ?? "—"}</td>
                        <td className={`px-3 py-1.5 text-right tabular-nums ${entry.direction === "in" ? "text-accent-text" : "text-rust-text"}`}>
                          {rupiah(entry.amount)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <EmptyState title="Tidak ada baris cash report" description="Berkas ini bukan cash report." />
            )}
          </Panel>
        </div>
      </div>
    </main>
  );
}
