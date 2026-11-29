"use client";

import { useEffect, useState } from "react";

import { EmptyState, ErrorState, LoadingState, PageHeader, Panel, Stat } from "@/components/ui";
import { api, query } from "@/lib/api";
import { angka, periode, persen, rupiah, tanggal } from "@/lib/format";
import type { LedgerResponse } from "@/lib/types";

const LIMIT = 100;

export default function LedgerPage() {
  const [data, setData] = useState<LedgerResponse | null>(null);
  const [periods, setPeriods] = useState<string[]>([]);
  const [period, setPeriod] = useState<string | null>(null);
  const [direction, setDirection] = useState("");
  const [category, setCategory] = useState("");
  const [search, setSearch] = useState("");
  const [offset, setOffset] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  function load(nextOffset = offset) {
    setLoading(true);
    setError(null);
    api<LedgerResponse>(
      `/api/v1/ledger${query({
        period,
        direction,
        category,
        q: search,
        offset: nextOffset,
        limit: LIMIT,
      })}`,
    )
      .then(setData)
      .catch((err) => setError(err instanceof Error ? err.message : "Gagal memuat ledger."))
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    api<{ periods: string[]; ledger_periods?: string[]; today: string }>("/api/v1/periods")
      .then((result) => {
        const withRows = result.ledger_periods?.length
          ? result.ledger_periods
          : result.periods;
        setPeriods(withRows);
        setPeriod(withRows[0] ?? result.today);
      })
      .catch(() => setPeriod(null));
  }, []);

  useEffect(() => {
    load(0);
    setOffset(0);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [period, direction, category]);

  const rows = data?.rows ?? [];
  const total = data?.total ?? 0;

  return (
    <main className="mx-auto max-w-7xl space-y-6 px-6 py-6">
      <PageHeader
        title="Ledger"
        subtitle="Satu baris untuk setiap transaksi yang masuk PnL dan non-PnL. Semua angka bisa ditelusuri."
      />

      <div className="grid gap-3 md:grid-cols-4">
        <Stat label="Transaksi" value={angka(data?.summary.count ?? 0)} />
        <Stat label="Total masuk" value={rupiah(data?.summary.total_in ?? 0)} tone="positive" />
        <Stat label="Total keluar" value={rupiah(data?.summary.total_out ?? 0)} tone="negative" />
        <Stat label="Net" value={rupiah(data?.summary.net ?? 0)} />
      </div>

      <Panel>
        <div className="grid gap-3 border-b border-border p-4 md:grid-cols-12">
          <select
            value={period ?? ""}
            onChange={(event) => setPeriod(event.target.value || null)}
            className="rounded-control border border-border bg-surface-subtle px-3 py-2 text-sm text-ink md:col-span-2"
            aria-label="Periode"
          >
            <option value="">Semua periode</option>
            {periods.map((item) => (
              <option key={item} value={item}>
                {periode(item)}
              </option>
            ))}
          </select>
          <select
            value={direction}
            onChange={(event) => setDirection(event.target.value)}
            className="rounded-control border border-border bg-surface-subtle px-3 py-2 text-sm text-ink md:col-span-2"
            aria-label="Arah"
          >
            <option value="">Semua arah</option>
            <option value="in">Masuk</option>
            <option value="out">Keluar</option>
          </select>
          <select
            value={category}
            onChange={(event) => setCategory(event.target.value)}
            className="rounded-control border border-border bg-surface-subtle px-3 py-2 text-sm text-ink md:col-span-3"
            aria-label="Kategori"
          >
            <option value="">Semua kategori</option>
            {(data?.options.categories ?? []).map((item) => (
              <option key={item} value={item}>
                {item}
              </option>
            ))}
          </select>
          <form
            className="flex gap-2 md:col-span-5"
            onSubmit={(event) => {
              event.preventDefault();
              load(0);
              setOffset(0);
            }}
          >
            <input
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Cari uraian..."
              className="min-w-0 flex-1 rounded-control border border-border bg-surface-subtle px-3 py-2 text-sm text-ink"
            />
            <button type="submit" className="rounded-control border border-border px-3 py-2 text-xs text-ink">
              Cari
            </button>
          </form>
        </div>

        {error ? <ErrorState message={error} onRetry={() => load(offset)} /> : null}
        {loading ? <LoadingState /> : null}
        {!loading && !rows.length ? (
          <EmptyState
            title="Tidak ada transaksi"
            description={
              periods.length
                ? `Periode ini kosong. Data tersedia di: ${periods.map((item) => periode(item)).join(", ")}.`
                : "Ubah filter atau jalankan closing."
            }
          />
        ) : null}

        {rows.length ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-border bg-surface-subtle text-text-secondary">
                <tr>
                  <th className="px-3 py-2 font-medium">Tanggal</th>
                  <th className="px-3 py-2 font-medium">Rekening</th>
                  <th className="px-3 py-2 font-medium">Uraian</th>
                  <th className="px-3 py-2 font-medium">Kategori</th>
                  <th className="px-3 py-2 font-medium">Grup</th>
                  <th className="px-3 py-2 font-medium">Sumber</th>
                  <th className="px-3 py-2 text-right font-medium">Confidence</th>
                  <th className="px-3 py-2 text-right font-medium">Nominal</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {rows.map((row) => (
                  <tr key={row.id} className="hover:bg-surface-subtle/60">
                    <td className="px-3 py-1.5">{tanggal(row.date)}</td>
                    <td className="px-3 py-1.5">{row.account}</td>
                    <td className="max-w-[280px] truncate px-3 py-1.5" title={row.description}>
                      {row.description}
                    </td>
                    <td className="px-3 py-1.5">{row.category}</td>
                    <td className="px-3 py-1.5">{row.grp}</td>
                    <td className="px-3 py-1.5">{row.category_source}</td>
                    <td className="px-3 py-1.5 text-right tabular-nums">{persen(row.confidence)}</td>
                    <td className={`px-3 py-1.5 text-right tabular-nums ${row.direction === "in" ? "text-accent-text" : "text-rust-text"}`}>
                      {rupiah(row.amount)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}

        <div className="flex items-center justify-between border-t border-border px-4 py-3 text-xs text-text-secondary">
          <span>
            {rows.length ? offset + 1 : 0}–{offset + rows.length} dari {angka(total)}
          </span>
          <div className="flex gap-2">
            <button
              type="button"
              disabled={offset === 0}
              onClick={() => {
                const next = Math.max(0, offset - LIMIT);
                setOffset(next);
                load(next);
              }}
              className="rounded-control border border-border px-2 py-1 disabled:opacity-40"
            >
              Sebelumnya
            </button>
            <button
              type="button"
              disabled={offset + LIMIT >= total}
              onClick={() => {
                const next = offset + LIMIT;
                setOffset(next);
                load(next);
              }}
              className="rounded-control border border-border px-2 py-1 disabled:opacity-40"
            >
              Berikutnya
            </button>
          </div>
        </div>
      </Panel>
    </main>
  );
}
