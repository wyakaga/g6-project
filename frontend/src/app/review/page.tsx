"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { EmptyState, ErrorState, LoadingState, PageHeader, Panel, StatusBadge } from "@/components/ui";
import { api } from "@/lib/api";
import { periode } from "@/lib/format";
import type { ClosingRow } from "@/lib/types";

export default function ReviewIndexPage() {
  const router = useRouter();
  const [rows, setRows] = useState<ClosingRow[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api<{ closings: ClosingRow[] }>("/api/v1/closings")
      .then((result) => {
        setRows(result.closings);
        const pending = result.closings.find((row) => row.pending_review > 0);
        if (pending) router.replace(`/closings/${pending.run_id}/review`);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Gagal memuat antrean."))
      .finally(() => setLoading(false));
  }, [router]);

  return (
    <main className="mx-auto max-w-5xl space-y-6 px-6 py-6">
      <PageHeader
        title="Review"
        subtitle="Antrean PIC dari closing yang masih menyisakan item berkeyakinan rendah."
      />
      {error ? <ErrorState message={error} /> : null}
      <Panel title="Closing dengan antrean">
        {loading ? <LoadingState /> : null}
        {!loading && !rows.some((row) => row.pending_review > 0) ? (
          <EmptyState
            title="Tidak ada antrean"
            description="Semua item sudah dijawab atau belum ada closing."
            action={
              <Link href="/closings" className="text-xs font-medium text-accent-text">
                Buka Closing
              </Link>
            }
          />
        ) : null}
        {rows.filter((row) => row.pending_review > 0).length ? (
          <ul className="divide-y divide-border">
            {rows
              .filter((row) => row.pending_review > 0)
              .map((row) => (
                <li key={row.run_id} className="flex items-center justify-between gap-3 px-4 py-3 text-sm">
                  <div>
                    <p className="font-medium text-ink">{periode(row.period)}</p>
                    <p className="text-[11px] text-text-secondary">{row.run_id}</p>
                  </div>
                  <div className="flex items-center gap-3">
                    <StatusBadge status={row.status} />
                    <span className="text-xs text-amber-text">{row.pending_review} item</span>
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
