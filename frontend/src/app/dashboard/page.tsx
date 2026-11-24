"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { EmptyState, ErrorState, LoadingState, PageHeader, Panel, Stat, StatusBadge } from "@/components/ui";
import { CategoryDonut, MonthlyChart } from "@/components/charts";
import { api, query } from "@/lib/api";
import { angka, periode, persen, rupiah, tanggal } from "@/lib/format";
import type { Dashboard } from "@/lib/types";

export default function DashboardPage() {
  const [data, setData] = useState<Dashboard | null>(null);
  const [period, setPeriod] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  function load(nextPeriod: string | null = period) {
    setLoading(true);
    setError(null);
    api<Dashboard>(`/api/v1/dashboard${query({ period: nextPeriod })}`)
      .then((result) => {
        setData(result);
        if (!nextPeriod) setPeriod(result.period);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Gagal memuat dashboard."))
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    load(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const summary = data?.summary;
  const reviewCount = data?.review.count ?? 0;

  return (
    <main className="mx-auto max-w-7xl space-y-6 px-6 py-6">
      <PageHeader
        title="Dashboard"
        subtitle="Ringkasan closing, kas, dan antrean tinjauan PIC. Semua angka berasal dari ledger."
        actions={
          <select
            value={period ?? ""}
            onChange={(event) => {
              const value = event.target.value || null;
              setPeriod(value);
              load(value);
            }}
            className="rounded-control border border-border bg-surface px-3 py-2 text-sm text-ink"
            aria-label="Pilih periode"
          >
            {(data?.periods ?? []).map((item) => (
              <option key={item} value={item}>
                {periode(item)}
              </option>
            ))}
          </select>
        }
      />

      {error ? <ErrorState message={error} onRetry={() => load(period)} /> : null}
      {loading && !data ? <LoadingState /> : null}

      {data ? (
        <>
          <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
            <Link href={`/ledger?period=${data.period ?? ""}`}>
              <Stat
                label="Laba bersih"
                value={summary ? rupiah(summary.net_profit) : "—"}
                hint={data.closing ? `Closing ${periode(data.period)}` : "Belum ada closing"}
                tone={summary && summary.net_profit < 0 ? "negative" : "positive"}
              />
            </Link>
            <Link href={`/ledger?period=${data.period ?? ""}&direction=in`}>
              <Stat label="Pendapatan" value={summary ? rupiah(summary.revenue) : "—"} />
            </Link>
            <Link href={`/ledger?period=${data.period ?? ""}&direction=out`}>
              <Stat
                label="Beban + HPP"
                value={
                  summary
                    ? rupiah(summary.cogs + summary.opex + summary.other_expense + summary.tax)
                    : "—"
                }
              />
            </Link>
            <Stat
              label="Perlu tinjauan"
              value={angka(reviewCount)}
              hint={reviewCount ? "Buka antrean review" : "Tidak ada item tertunda"}
              tone={reviewCount ? "negative" : "default"}
            />
          </div>

          {data.closing ? (
            <div className="flex flex-wrap items-center gap-3 rounded-card border border-border bg-surface px-4 py-3 text-sm">
              <span className="text-text-secondary">Status closing</span>
              <StatusBadge status={data.closing.status} />
              <span className="text-text-secondary">Invarian</span>
              <span className={data.closing.invariants_passed ? "text-accent-text" : "text-rust-text"}>
                {data.closing.invariants_passed ? "lolos" : "gagal"}
              </span>
              <Link
                href={`/closings/${data.closing.run_id}`}
                className="ml-auto text-xs font-medium text-accent-text hover:underline"
              >
                Lihat closing
              </Link>
              {reviewCount ? (
                <Link
                  href={`/closings/${data.closing.run_id}/review`}
                  className="text-xs font-medium text-amber-text hover:underline"
                >
                  Tinjau {reviewCount} item
                </Link>
              ) : null}
            </div>
          ) : null}

          <div className="grid gap-6 xl:grid-cols-12">
            <Panel title="Tren pendapatan dan laba bersih" subtitle="Enam periode closing terakhir" className="xl:col-span-7">
              <MonthlyChart data={data.monthly} />
            </Panel>
            <Panel title="Komposisi pengeluaran" subtitle="Kategori keluar yang masuk PnL" className="xl:col-span-5">
              <CategoryDonut data={data.spend_by_category} />
            </Panel>
          </div>

          <div className="grid gap-6 xl:grid-cols-12">
            <Panel title="Kas per rekening" subtitle="Saldo akhir dari statement dan cash report" className="xl:col-span-5">
              {data.cash.length ? (
                <div className="divide-y divide-border">
                  {data.cash.map((account) => (
                    <div key={account.account} className="flex items-center justify-between px-4 py-3">
                      <div>
                        <p className="text-sm font-medium text-ink">{account.account}</p>
                        <p className="text-[11px] text-text-secondary">
                          per {account.as_of} · {account.source}
                        </p>
                      </div>
                      <p className="font-display text-base font-semibold tabular-nums text-ink">
                        {rupiah(account.closing_balance)}
                      </p>
                    </div>
                  ))}
                </div>
              ) : (
                <EmptyState title="Belum ada saldo" description="Unggah mutasi bank dan cash report untuk periode ini." />
              )}
            </Panel>

            <Panel title="Pengeluaran per kategori" subtitle="Hanya transaksi keluar yang masuk PnL" className="xl:col-span-7">
              {data.spend_by_category.length ? (
                <div className="space-y-3 p-4">
                  {data.spend_by_category.slice(0, 8).map((item) => {
                    const max = Math.max(...data.spend_by_category.map((row) => row.total), 1);
                    return (
                      <div key={item.category}>
                        <div className="flex items-center justify-between text-xs">
                          <span className="text-ink">{item.category}</span>
                          <span className="tabular-nums text-text-secondary">
                            {rupiah(item.total)} · {angka(item.count)} transaksi
                          </span>
                        </div>
                        <div className="mt-1 h-1.5 rounded-full bg-surface-subtle">
                          <div
                            className="h-full rounded-full bg-rust-fill"
                            style={{ width: `${Math.max(2, (item.total / max) * 100)}%` }}
                          />
                        </div>
                      </div>
                    );
                  })}
                </div>
              ) : (
                <EmptyState title="Belum ada pengeluaran" description="Data muncul setelah closing selesai." />
              )}
            </Panel>
          </div>

          <div className="grid gap-6 xl:grid-cols-2">
            <Panel
              title="Antrean tinjauan PIC"
              subtitle={`${angka(reviewCount)} item menunggu keputusan`}
              actions={
                data.closing && reviewCount ? (
                  <Link href={`/closings/${data.closing.run_id}/review`} className="text-xs font-medium text-accent-text">
                    Buka antrean
                  </Link>
                ) : null
              }
            >
              {data.review.items.length ? (
                <div className="divide-y divide-border">
                  {data.review.items.slice(0, 5).map((item) => (
                    <div key={item.id} className="px-4 py-3">
                      <div className="flex items-center justify-between gap-2 text-xs">
                        <span className="font-medium text-ink">{item.description}</span>
                        <span className="tabular-nums text-text-secondary">{rupiah(item.amount)}</span>
                      </div>
                      <p className="mt-0.5 text-[11px] text-text-secondary">
                        {tanggal(item.date)} · {item.account} · saran {item.suggestion} ·{" "}
                        {persen(item.confidence)}
                      </p>
                    </div>
                  ))}
                </div>
              ) : (
                <EmptyState title="Antrean bersih" description="Tidak ada transaksi berkeyakinan rendah." />
              )}
            </Panel>

            <Panel title="Kelengkapan data" subtitle="Cell kosong berarti belum ada transaksi tercatat">
              <div className="space-y-3 p-4">
                {data.completeness.missing_statements.length ? (
                  <div className="rounded-control border border-amber/40 bg-amber/10 px-3 py-2 text-xs text-amber-text">
                    {data.completeness.missing_statements.map((item) => (
                      <p key={item.account}>
                        {item.account}: {item.message}
                      </p>
                    ))}
                  </div>
                ) : (
                  <p className="text-xs text-accent-text">Semua statement bank yang diharapkan tersedia.</p>
                )}
                <div className="grid grid-cols-10 gap-1">
                  {data.completeness.days.map((day) => (
                    <div
                      key={day.date}
                      title={`${day.date}: ${day.entries} ledger, ${day.chat_entries} chat`}
                      className={`aspect-square rounded-[3px] ${
                        day.has_data ? "bg-accent-fill/70" : "bg-surface-subtle"
                      }`}
                    />
                  ))}
                </div>
                <div className="flex flex-wrap gap-3 text-[11px] text-text-secondary">
                  {Object.entries(data.completeness.issues_by_code).map(([code, count]) => (
                    <span key={code}>
                      {code}: <span className="text-ink">{count}</span>
                    </span>
                  ))}
                  {!Object.keys(data.completeness.issues_by_code).length ? (
                    <span>Tidak ada issue ingestion.</span>
                  ) : null}
                </div>
              </div>
            </Panel>
          </div>

          <div className="grid gap-3 md:grid-cols-2">
            {[data.runs.ingestion, data.runs.closing].map((run, index) => (
              <div key={index} className="rounded-card border border-border bg-surface px-4 py-3 text-xs">
                <p className="font-medium text-ink">{index === 0 ? "Run ingestion terakhir" : "Run closing terakhir"}</p>
                {run ? (
                  <p className="mt-1 text-text-secondary">
                    {run.run_id} · {run.llm_calls} LLM · {angka(run.tokens_in + run.tokens_out)} token ·{" "}
                    {run.cost_usd !== null ? `$${run.cost_usd.toFixed(4)}` : "biaya belum diset"}
                  </p>
                ) : (
                  <p className="mt-1 text-text-secondary">Belum ada run.</p>
                )}
              </div>
            ))}
          </div>
        </>
      ) : null}
    </main>
  );
}
