"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";

import { EmptyState, ErrorState, LoadingState, PageHeader, Panel } from "@/components/ui";
import { api } from "@/lib/api";
import { angka, waktu } from "@/lib/format";
import type { DocumentRow } from "@/lib/types";

const TYPE_LABEL: Record<string, string> = {
  mutasi: "Mutasi bank",
  cash_report: "Cash report",
  policy: "SOP / Kebijakan",
  bukti: "Foto bukti",
};

const IMAGE_TYPES = new Set(["bukti"]);

type Group = "semua" | "dokumen" | "foto";

function label(docType: string): string {
  return TYPE_LABEL[docType] ?? docType;
}

export default function DocumentsPage() {
  const [documents, setDocuments] = useState<DocumentRow[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [issuesOnly, setIssuesOnly] = useState(false);
  const [group, setGroup] = useState<Group>("semua");
  const [type, setType] = useState<string>("semua");
  const [query, setQuery] = useState("");

  useEffect(() => {
    setLoading(true);
    api<{ documents: DocumentRow[] }>(`/api/v1/documents${issuesOnly ? "?issues=1" : ""}`)
      .then((result) => setDocuments(result.documents))
      .catch((err) => setError(err instanceof Error ? err.message : "Gagal memuat dokumen."))
      .finally(() => setLoading(false));
  }, [issuesOnly]);

  const counts = useMemo(() => {
    const foto = documents.filter((doc) => IMAGE_TYPES.has(doc.doc_type)).length;
    return { semua: documents.length, foto, dokumen: documents.length - foto };
  }, [documents]);

  const types = useMemo(() => {
    const seen = new Map<string, number>();
    for (const doc of documents) seen.set(doc.doc_type, (seen.get(doc.doc_type) ?? 0) + 1);
    return [...seen.entries()].sort((a, b) => b[1] - a[1]);
  }, [documents]);

  const visible = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return documents.filter((doc) => {
      const isFoto = IMAGE_TYPES.has(doc.doc_type);
      if (group === "foto" && !isFoto) return false;
      if (group === "dokumen" && isFoto) return false;
      if (type !== "semua" && doc.doc_type !== type) return false;
      if (needle && !doc.name.toLowerCase().includes(needle)) return false;
      return true;
    });
  }, [documents, group, type, query]);

  const chips: { key: Group; text: string; total: number }[] = [
    { key: "semua", text: "Semua", total: counts.semua },
    { key: "dokumen", text: "Dokumen", total: counts.dokumen },
    { key: "foto", text: "Foto bukti", total: counts.foto },
  ];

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

      <div className="flex flex-wrap items-center gap-2">
        <div className="flex flex-wrap gap-1 rounded-control border border-border bg-surface-subtle p-1">
          {chips.map((chip) => {
            const active = group === chip.key;
            return (
              <button
                key={chip.key}
                type="button"
                onClick={() => setGroup(chip.key)}
                className={`rounded-control px-3 py-1.5 text-xs font-medium transition-colors ${
                  active ? "bg-accent-text text-canvas" : "text-text-secondary hover:text-ink"
                }`}
              >
                {chip.text}
                <span className={`ml-1.5 tabular-nums ${active ? "text-canvas/70" : ""}`}>
                  {angka(chip.total)}
                </span>
              </button>
            );
          })}
        </div>

        <select
          value={type}
          onChange={(event) => setType(event.target.value)}
          className="rounded-control border border-border bg-surface-subtle px-3 py-2 text-xs text-ink"
        >
          <option value="semua">Semua tipe</option>
          {types.map(([name, total]) => (
            <option key={name} value={name}>
              {label(name)} ({total})
            </option>
          ))}
        </select>

        <input
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="Cari nama berkas..."
          className="min-w-[180px] flex-1 rounded-control border border-border bg-surface-subtle px-3 py-2 text-xs text-ink md:max-w-xs"
        />
      </div>

      <Panel title={`${angka(visible.length)} dari ${angka(documents.length)} dokumen`}>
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
        {!loading && documents.length > 0 && !visible.length ? (
          <EmptyState
            title="Tidak ada yang cocok"
            description="Ubah filter atau kata kunci pencarian."
          />
        ) : null}
        {visible.length ? (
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
                  <th className="px-4 py-2 font-medium">Terakhir masuk</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {visible.map((doc) => (
                  <tr key={doc.id}>
                    <td className="max-w-[320px] px-4 py-2">
                      <Link href={`/documents/${doc.id}`} className="font-medium text-ink hover:text-accent-text">
                        {doc.name}
                      </Link>
                      <span className="block text-[10px] text-text-secondary">{doc.hash.slice(0, 12)}</span>
                    </td>
                    <td className="px-4 py-2">
                      <span
                        className={`rounded px-1.5 py-0.5 text-[10px] ${
                          IMAGE_TYPES.has(doc.doc_type)
                            ? "bg-surface-subtle text-text-secondary"
                            : "bg-accent-fill/10 text-accent-text"
                        }`}
                      >
                        {label(doc.doc_type)}
                      </span>
                    </td>
                    <td className="px-4 py-2">{doc.account ?? "—"}</td>
                    <td className="px-4 py-2 text-right tabular-nums">{doc.n_bank_lines}</td>
                    <td className="px-4 py-2 text-right tabular-nums">{doc.n_book_entries}</td>
                    <td className="px-4 py-2 text-right tabular-nums">{doc.n_evidences}</td>
                    <td className={`px-4 py-2 text-right tabular-nums ${doc.issue_count ? "text-rust-text" : ""}`}>
                      {doc.issue_count}
                    </td>
                    <td className="px-4 py-2 whitespace-nowrap tabular-nums">{waktu(doc.last_seen_at)}</td>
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
