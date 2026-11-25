"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import {
  EmptyState,
  ErrorState,
  LoadingState,
  PageHeader,
  Panel,
  StatusBadge,
} from "@/components/ui";
import { api } from "@/lib/api";
import { periode, rupiah, tanggal } from "@/lib/format";
import type { ChatEntry, ClosingRow } from "@/lib/types";

interface CategoryRow {
  name: string;
}

const OPEN_STATUS = new Set(["draft", "possible_duplicate", "pending"]);

export default function ReviewIndexPage() {
  const [rows, setRows] = useState<ClosingRow[]>([]);
  const [entries, setEntries] = useState<ChatEntry[]>([]);
  const [categories, setCategories] = useState<string[]>([]);
  const [draftCategories, setDraftCategories] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    Promise.all([
      api<{ closings: ClosingRow[] }>("/api/v1/closings"),
      api<{ entries: ChatEntry[] }>("/api/v1/chat/entries?status=open"),
      api<{ categories: CategoryRow[] }>("/api/v1/categories"),
    ])
      .then(([closings, chat, cats]) => {
        setRows(closings.closings);
        setEntries(chat.entries.filter((entry) => OPEN_STATUS.has(entry.status)));
        setCategories(cats.categories.map((item) => item.name));
        setDraftCategories((current) => {
          const next = { ...current };
          for (const entry of chat.entries) {
            next[entry.id] = next[entry.id] ?? entry.category ?? "";
          }
          return next;
        });
      })
      .catch((err) =>
        setError(err instanceof Error ? err.message : "Gagal memuat antrean."),
      )
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function decide(entryId: string, action: "confirm" | "reject") {
    setBusy(entryId);
    setError(null);
    try {
      const body =
        action === "confirm"
          ? JSON.stringify({ category: draftCategories[entryId] || undefined })
          : undefined;
      await api(`/api/v1/chat/entries/${entryId}/${action}`, {
        method: "POST",
        body,
      });
      window.dispatchEvent(new Event("review-changed"));
      load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal memproses entri.");
    } finally {
      setBusy(null);
    }
  }

  const pendingClosings = rows.filter((row) => row.pending_review > 0);

  return (
    <main className="mx-auto max-w-5xl space-y-6 px-6 py-6">
      <PageHeader
        title="Review"
        subtitle="Antrean PIC: entri chat yang belum dikonfirmasi dan closing yang masih menyisakan item berkeyakinan rendah."
      />
      {error ? <ErrorState message={error} onRetry={load} /> : null}

      <Panel
        title="Entri chat menunggu konfirmasi"
        subtitle="Draft dan kemungkinan duplikat. Konfirmasi memasukkan entri ke closing periode berikutnya; tolak berarti tidak pernah masuk ledger."
      >
        {loading ? <LoadingState /> : null}
        {!loading && !entries.length ? (
          <EmptyState
            title="Tidak ada entri chat"
            description="Semua entri chat sudah dikonfirmasi atau ditolak."
            action={
              <Link href="/chat" className="text-xs font-medium text-accent-text">
                Buka Chat
              </Link>
            }
          />
        ) : null}
        {entries.length ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-border bg-surface-subtle text-text-secondary">
                <tr>
                  <th className="px-4 py-2 font-medium">Tanggal</th>
                  <th className="px-4 py-2 font-medium">Keterangan</th>
                  <th className="px-4 py-2 font-medium">Rekening</th>
                  <th className="px-4 py-2 text-right font-medium">Nominal</th>
                  <th className="px-4 py-2 font-medium">Kategori</th>
                  <th className="px-4 py-2 font-medium">Status</th>
                  <th className="px-4 py-2 text-right font-medium">Aksi</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {entries.map((entry) => (
                  <tr key={entry.id} className="align-middle">
                    <td className="whitespace-nowrap px-4 py-2 text-text-secondary">
                      {tanggal(entry.date)}
                    </td>
                    <td className="px-4 py-2 text-ink">
                      <p className="max-w-[280px] truncate" title={entry.description}>
                        {entry.description}
                      </p>
                      <p className="text-[11px] text-text-secondary">{entry.id}</p>
                    </td>
                    <td className="whitespace-nowrap px-4 py-2 text-text-secondary">
                      {entry.account ?? "—"}
                    </td>
                    <td
                      className={`whitespace-nowrap px-4 py-2 text-right tabular-nums ${
                        entry.direction === "in" ? "text-accent-text" : "text-rust-text"
                      }`}
                    >
                      {entry.direction === "in" ? "+" : "−"}
                      {rupiah(entry.amount)}
                    </td>
                    <td className="px-4 py-2">
                      <select
                        aria-label={`Kategori untuk ${entry.id}`}
                        value={draftCategories[entry.id] ?? ""}
                        onChange={(event) =>
                          setDraftCategories((current) => ({
                            ...current,
                            [entry.id]: event.target.value,
                          }))
                        }
                        className="w-full min-w-[140px] rounded-control border border-border bg-surface-subtle px-2 py-1 text-xs text-ink"
                      >
                        <option value="">(biarkan)</option>
                        {categories.map((name) => (
                          <option key={name} value={name}>
                            {name}
                          </option>
                        ))}
                      </select>
                    </td>
                    <td className="whitespace-nowrap px-4 py-2">
                      <StatusBadge status={entry.status} />
                    </td>
                    <td className="whitespace-nowrap px-4 py-2 text-right">
                      <div className="flex items-center justify-end gap-2">
                        <button
                          type="button"
                          disabled={busy === entry.id}
                          onClick={() => void decide(entry.id, "confirm")}
                          className="rounded-control border border-border px-2 py-1 text-[11px] font-medium text-accent-text disabled:opacity-50"
                        >
                          Konfirmasi
                        </button>
                        <button
                          type="button"
                          disabled={busy === entry.id}
                          onClick={() => void decide(entry.id, "reject")}
                          className="rounded-control border border-border px-2 py-1 text-[11px] font-medium text-rust-text disabled:opacity-50"
                        >
                          Tolak
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
      </Panel>

      <Panel title="Closing dengan antrean">
        {loading ? <LoadingState /> : null}
        {!loading && !pendingClosings.length ? (
          <EmptyState
            title="Tidak ada antrean closing"
            description="Semua item sudah dijawab atau belum ada closing."
            action={
              <Link href="/closings" className="text-xs font-medium text-accent-text">
                Buka Closing
              </Link>
            }
          />
        ) : null}
        {pendingClosings.length ? (
          <ul className="divide-y divide-border">
            {pendingClosings.map((row) => (
              <li
                key={row.run_id}
                className="flex items-center justify-between gap-3 px-4 py-3 text-sm"
              >
                <div>
                  <p className="font-medium text-ink">{periode(row.period)}</p>
                  <p className="text-[11px] text-text-secondary">{row.run_id}</p>
                </div>
                <div className="flex items-center gap-3">
                  <StatusBadge status={row.status} />
                  <span className="text-xs text-amber-text">
                    {row.pending_review} item
                  </span>
                  <Link
                    href={`/closings/${row.run_id}/review`}
                    className="text-xs font-medium text-accent-text"
                  >
                    Tinjau
                  </Link>
                </div>
              </li>
            ))}
          </ul>
        ) : null}
      </Panel>
    </main>
  );
}
