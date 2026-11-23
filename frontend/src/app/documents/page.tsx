"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { EmptyState, ErrorState, LoadingState, PageHeader, Panel } from "@/components/ui";
import { api } from "@/lib/api";
import { angka, tanggal } from "@/lib/format";
import type { DocumentRow } from "@/lib/types";

export default function DocumentsPage() {
  const [documents, setDocuments] = useState<DocumentRow[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [issuesOnly, setIssuesOnly] = useState(false);

  useEffect(() => {
    setLoading(true);
    api<{ documents: DocumentRow[] }>(`/api/v1/documents${issuesOnly ? "?issues=1" : ""}`)
      .then((result) => setDocuments(result.documents))
      .catch((err) => setError(err instanceof Error ? err.message : "Gagal memuat dokumen."))
      .finally(() => setLoading(false));
  }, [issuesOnly]);

  return (
    <main className="mx-auto max-w-7xl space-y-6 px-6 py-6">
      <PageHeader
        title="Documents"
        subtitle="Semua berkas yang pernah di-ingest, beserta issue dan hasil parsing."
        actions={
          <label className="flex items-center gap-2 text-xs text-ink">
            <input
              type="checkbox"
              checked={issuesOnly}
              onChange={(event) => setIssuesOnly(event.target.checked)}
            />
            Hanya yang bermasalah
          </label>
        }
      />
      {error ? <ErrorState message={error} /> : null}
      <Panel title={`${angka(documents.length)} dokumen`}>
        {loading ? <LoadingState /> : null}
        {!loading && !documents.length ? (
          <EmptyState
            title="Belum ada dokumen"
            description="Unggah berkas terlebih dahulu."
            action={
              <Link href="/upload" className="text-xs font-medium text-accent-text">
                Buka Upload
              </Link>
            }
          />
        ) : null}
        {documents.length ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-border text-text-secondary">
                <tr>
                  <th className="px-4 py-2 font-medium">Berkas</th>
                  <th className="px-4 py-2 font-medium">Tipe</th>
                  <th className="px-4 py-2 font-medium">Rekening</th>
                  <th className="px-4 py-2 text-right font-medium">Bank</th>
                  <th className="px-4 py-2 text-right font-medium">Buku</th>
                  <th className="px-4 py-2 text-right font-medium">Nota</th>
                  <th className="px-4 py-2 text-right font-medium">Issue</th>
                  <th className="px-4 py-2 font-medium">Terakhir</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {documents.map((doc) => (
                  <tr key={doc.id}>
                    <td className="max-w-[320px] px-4 py-2">
                      <Link href={`/documents/${doc.id}`} className="font-medium text-ink hover:text-accent-text">
                        {doc.name}
                      </Link>
                      <span className="block text-[10px] text-text-secondary">{doc.hash.slice(0, 12)}</span>
                    </td>
                    <td className="px-4 py-2">{doc.doc_type}</td>
                    <td className="px-4 py-2">{doc.account ?? "—"}</td>
                    <td className="px-4 py-2 text-right tabular-nums">{doc.n_bank_lines}</td>
                    <td className="px-4 py-2 text-right tabular-nums">{doc.n_book_entries}</td>
                    <td className="px-4 py-2 text-right tabular-nums">{doc.n_evidences}</td>
                    <td className={`px-4 py-2 text-right tabular-nums ${doc.issue_count ? "text-rust-text" : ""}`}>
                      {doc.issue_count}
                    </td>
                    <td className="px-4 py-2">{tanggal(doc.last_seen_at, "long")}</td>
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
