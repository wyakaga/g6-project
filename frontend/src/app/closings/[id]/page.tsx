"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

import { EmptyState, ErrorState, LoadingState, PageHeader, Panel, Stat, StatusBadge } from "@/components/ui";
import { api } from "@/lib/api";
import { angka, periode, rupiah, tanggal } from "@/lib/format";
import type { ClosingDetail } from "@/lib/types";

export default function ClosingDetailPage() {
  const params = useParams<{ id: string }>();
  const [data, setData] = useState<ClosingDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!params.id) return;
    setLoading(true);
    api<ClosingDetail>(`/api/v1/closings/${params.id}`)
      .then(setData)
      .catch((err) => setError(err instanceof Error ? err.message : "Gagal memuat closing."))
      .finally(() => setLoading(false));
  }, [params.id]);

  if (loading) return <main className="mx-auto max-w-7xl px-6 py-6"><LoadingState /></main>;
  if (error) return <main className="mx-auto max-w-7xl px-6 py-6"><ErrorState message={error} /></main>;
  if (!data) return null;

  const pnl = data.pnl;
  const closing = data.closing;

  return (
    <main className="mx-auto max-w-7xl space-y-6 px-6 py-6">
      <PageHeader
        title={`Closing ${periode(data.period)}`}
        subtitle={data.run_id}
        actions={
          <div className="flex gap-3">
            {data.review.pending ? (
              <Link href={`/closings/${data.run_id}/review`} className="text-xs font-medium text-amber-text">
                Tinjau {data.review.pending} item
              </Link>
            ) : null}
            <Link href="/closings" className="text-xs font-medium text-accent-text">
              Kembali
            </Link>
          </div>
        }
      />

      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
        <Stat label="Laba bersih" value={pnl ? rupiah(pnl.net_profit) : "—"} tone={pnl && pnl.net_profit < 0 ? "negative" : "positive"} />
        <Stat label="Pendapatan" value={pnl ? rupiah(pnl.revenue) : "—"} />
        <Stat label="HPP" value={pnl ? rupiah(pnl.cogs) : "—"} />
        <Stat label="Beban operasional" value={pnl ? rupiah(pnl.opex) : "—"} />
      </div>

      <div className="flex flex-wrap items-center gap-3 rounded-card border border-border bg-surface px-4 py-3 text-xs">
        {closing ? <StatusBadge status={closing.status} /> : <StatusBadge status="none" />}
        <span className="text-text-secondary">Invarian</span>
        <span className={data.invariants.every((item) => item.passed) ? "text-accent-text" : "text-rust-text"}>
          {data.invariants.every((item) => item.passed) ? "semua lolos" : "ada yang gagal"}
        </span>
        <span className="text-text-secondary">Verdict</span>
        <span className={data.verdict?.passed === false ? "text-rust-text" : "text-accent-text"}>
          {data.verdict ? (data.verdict.passed ? "lolos" : "gagal") : "—"}
        </span>
        <span className="text-text-secondary">Packet</span>
        <span className={data.packet?.sha256_ok ? "text-accent-text" : "text-amber-text"}>
          {data.packet ? (data.packet.sha256_ok ? "sha256 cocok" : "sha256 tidak cocok") : "belum ada"}
        </span>
        {closing?.finished_at ? (
          <span className="ml-auto text-text-secondary">{tanggal(closing.finished_at, "long")}</span>
        ) : null}
      </div>

      <div className="grid gap-6 xl:grid-cols-12">
        <Panel title="Laba rugi" className="xl:col-span-5">
          {pnl ? (
            <dl className="divide-y divide-border text-sm">
              {[
                ["Pendapatan", pnl.revenue],
                ["HPP", pnl.cogs],
                ["Laba kotor", pnl.gross_profit],
                ["Beban operasional", pnl.opex],
                ["Laba operasional", pnl.operating_profit],
                ["Pendapatan lain", pnl.other_income],
                ["Beban lain", pnl.other_expense],
                ["Pajak", pnl.tax],
                ["Laba bersih", pnl.net_profit],
              ].map(([label, value]) => (
                <div key={String(label)} className="flex items-center justify-between px-4 py-2">
                  <dt className={label === "Laba bersih" ? "font-semibold text-ink" : "text-text-secondary"}>{label}</dt>
                  <dd className={`tabular-nums ${label === "Laba bersih" ? "font-semibold text-ink" : "text-ink"}`}>
                    {rupiah(Number(value))}
                  </dd>
                </div>
              ))}
            </dl>
          ) : (
            <EmptyState title="PnL belum tersedia" description="Closing mungkin belum selesai." />
          )}
        </Panel>

        <div className="space-y-6 xl:col-span-7">
          <Panel title="Invarian">
            {data.invariants.length ? (
              <ul className="divide-y divide-border text-xs">
                {data.invariants.map((item, index) => (
                  <li key={`${item.name}-${index}`} className="flex items-start justify-between gap-3 px-4 py-2">
                    <div>
                      <p className={item.passed ? "text-accent-text" : "text-rust-text"}>
                        {item.passed ? "lolos" : "gagal"} · {item.name}
                      </p>
                      <p className="mt-0.5 text-text-secondary">{item.detail}</p>
                    </div>
                  </li>
                ))}
              </ul>
            ) : (
              <EmptyState title="Belum ada invarian" />
            )}
          </Panel>

          <Panel title="Laporan naratif" subtitle="Setiap angka harus ada di fakta">
            {data.report ? (
              <p className="whitespace-pre-wrap p-4 text-sm leading-relaxed text-ink">{data.report}</p>
            ) : (
              <EmptyState title="Belum ada laporan" description="Laporan dibuat setelah invarian lolos." />
            )}
          </Panel>

          <Panel title="Packet audit">
            {data.packet ? (
              <div className="space-y-2 p-4 text-xs">
                <p className="text-text-secondary">sha256</p>
                <p className="break-all text-ink">{data.packet.sha256}</p>
                <p className={data.packet.sha256_ok ? "text-accent-text" : "text-rust-text"}>
                  {data.packet.sha256_ok ? "Hash cocok" : "Hash tidak cocok"}
                </p>
                <div className="flex flex-wrap gap-2 pt-2">
                  {data.packet.artifacts.map((artifact) => (
                    <a
                      key={artifact.name}
                      href={`${process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000"}/api/v1/closings/${data.run_id}/packet/${artifact.name}`}
                      className="rounded-control border border-border bg-surface-subtle px-2 py-1 text-text-secondary hover:text-ink"
                    >
                      {artifact.name}
                    </a>
                  ))}
                </div>
              </div>
            ) : (
              <EmptyState title="Packet belum dibuat" />
            )}
          </Panel>
        </div>
      </div>

      <Panel title="Transaksi hasil pencocokan" subtitle={`${angka(data.transactions.length)} transaksi`}>
        {data.transactions.length ? (
          <div className="max-h-[520px] overflow-auto">
            <table className="w-full text-left text-xs">
              <thead className="sticky top-0 border-b border-border bg-surface-subtle text-text-secondary">
                <tr>
                  <th className="px-3 py-2 font-medium">Tanggal</th>
                  <th className="px-3 py-2 font-medium">Rekening</th>
                  <th className="px-3 py-2 font-medium">Uraian</th>
                  <th className="px-3 py-2 font-medium">Kategori</th>
                  <th className="px-3 py-2 font-medium">Sumber</th>
                  <th className="px-3 py-2 text-right font-medium">Nominal</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {data.transactions.map((tx) => (
                  <tr key={tx.id}>
                    <td className="px-3 py-1.5">{tanggal(tx.date)}</td>
                    <td className="px-3 py-1.5">{tx.account}</td>
                    <td className="max-w-[280px] truncate px-3 py-1.5">{tx.description}</td>
                    <td className="px-3 py-1.5">{tx.category ?? "—"}</td>
                    <td className="px-3 py-1.5">{tx.category_source ?? "—"}</td>
                    <td className={`px-3 py-1.5 text-right tabular-nums ${tx.direction === "in" ? "text-accent-text" : "text-rust-text"}`}>
                      {rupiah(tx.amount)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <EmptyState title="Tidak ada transaksi" />
        )}
      </Panel>

      <Panel title="Issue closing" subtitle={`${angka(data.issues.length)} issue`}>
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
          <EmptyState title="Tidak ada issue" />
        )}
      </Panel>
    </main>
  );
}
