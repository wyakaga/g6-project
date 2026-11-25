"use client";

import { useEffect, useState } from "react";

import { ErrorState, LoadingState, PageHeader, Panel, ProgressBar, Stat } from "@/components/ui";
import { ModelSettings } from "@/components/model-settings";
import { api } from "@/lib/api";
import { angka } from "@/lib/format";
import type { SettingsResponse } from "@/lib/types";

export default function SettingsPage() {
  const [data, setData] = useState<SettingsResponse | null>(null);
  const [daily, setDaily] = useState("");
  const [weekly, setWeekly] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [loading, setLoading] = useState(true);

  function load() {
    setLoading(true);
    api<SettingsResponse>("/api/v1/settings")
      .then((result) => {
        setData(result);
        setDaily(String(result.chat.daily.limit));
        setWeekly(String(result.chat.weekly.limit));
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Gagal memuat settings."))
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    load();
  }, []);

  async function save(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setSaved(false);
    try {
      const result = await api<SettingsResponse>("/api/v1/settings", {
        method: "PUT",
        body: JSON.stringify({
          chat_daily_tokens: Number(daily),
          chat_weekly_tokens: Number(weekly),
        }),
      });
      setData(result);
      setSaved(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal menyimpan settings.");
    }
  }

  return (
    <main className="mx-auto max-w-5xl space-y-6 px-6 py-6">
      <PageHeader
        title="Settings"
        subtitle="Model, API key, OCR, dan kuota token chat. Nilai di .env jadi default kalau di sini dikosongkan."
      />
      {error ? <ErrorState message={error} onRetry={load} /> : null}
      {loading && !data ? <LoadingState /> : null}

      <ModelSettings />

      {data ? (
        <>
          <div className="grid gap-3 md:grid-cols-3">
            <Stat label="Token hari ini" value={`${angka(data.chat.daily.used)} / ${angka(data.chat.daily.limit)}`} />
            <Stat label="Token minggu ini" value={`${angka(data.chat.weekly.used)} / ${angka(data.chat.weekly.limit)}`} />
            <Stat label="Sisa hari ini" value={data.chat.daily.remaining === null ? "tanpa batas" : angka(data.chat.daily.remaining)} />
          </div>

          <Panel title="Kuota token chat" subtitle="Hanya chat yang dihitung; ingestion dan closing tidak mengurangi kuota.">
            <form onSubmit={save} className="grid gap-4 p-4 md:grid-cols-2">
              <div>
                <label htmlFor="daily" className="text-xs font-medium text-ink">
                  Kuota per hari
                </label>
                <input
                  id="daily"
                  type="number"
                  min={0}
                  value={daily}
                  onChange={(event) => setDaily(event.target.value)}
                  className="mt-1 w-full rounded-control border border-border bg-surface-subtle px-3 py-2 text-sm text-ink"
                />
                <p className="mt-1 text-[11px] text-text-secondary">Direset setiap hari.</p>
              </div>
              <div>
                <label htmlFor="weekly" className="text-xs font-medium text-ink">
                  Kuota per minggu
                </label>
                <input
                  id="weekly"
                  type="number"
                  min={0}
                  value={weekly}
                  onChange={(event) => setWeekly(event.target.value)}
                  className="mt-1 w-full rounded-control border border-border bg-surface-subtle px-3 py-2 text-sm text-ink"
                />
                <p className="mt-1 text-[11px] text-text-secondary">Dihitung Senin sampai hari ini.</p>
              </div>
              <div className="flex items-center gap-3 md:col-span-2">
                <button
                  type="submit"
                  className="rounded-control bg-accent-fill px-4 py-2 text-sm font-semibold text-canvas"
                >
                  Simpan kuota
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setDaily(String(data.defaults.chat_daily_tokens));
                    setWeekly(String(data.defaults.chat_weekly_tokens));
                  }}
                  className="rounded-control border border-border px-4 py-2 text-sm text-ink"
                >
                  Reset ke default
                </button>
                {saved ? <span className="text-xs text-accent-text">Tersimpan.</span> : null}
              </div>
            </form>
          </Panel>

          <Panel title="Pemakaian">
            <div className="space-y-4 p-4">
              <div>
                <div className="flex items-center justify-between text-xs">
                  <span className="text-ink">Hari ini · {data.chat.day}</span>
                  <span className="text-text-secondary">{data.chat.daily.percent}% terpakai</span>
                </div>
                <div className="mt-1">
                  <ProgressBar percent={data.chat.daily.percent} tone={data.chat.daily.percent > 85 ? "rust" : "accent"} />
                </div>
              </div>
              <div>
                <div className="flex items-center justify-between text-xs">
                  <span className="text-ink">Minggu ini · mulai {data.chat.week_start}</span>
                  <span className="text-text-secondary">{data.chat.weekly.percent}% terpakai</span>
                </div>
                <div className="mt-1">
                  <ProgressBar percent={data.chat.weekly.percent} tone={data.chat.weekly.percent > 85 ? "rust" : "accent"} />
                </div>
              </div>
            </div>
          </Panel>
        </>
      ) : null}
    </main>
  );
}
