"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Bot,
  CheckCircle2,
  KeyRound,
  Loader2,
  PlugZap,
  Save,
  ScanText,
  Scale,
  XCircle,
} from "lucide-react";

import { ErrorState, LoadingState, Panel } from "@/components/ui";
import { api } from "@/lib/api";
import type {
  ConnectionTest,
  ModelRole,
  ModelsResponse,
  ValueSource,
} from "@/lib/types";
import { cn } from "@/lib/utils";

const INPUT =
  "mt-1 w-full rounded-control border border-border bg-surface-subtle px-3 py-2 text-sm text-ink";

const ROLE_INFO = {
  llm: {
    title: "Language model (LLM)",
    description:
      "Dipakai untuk OCR vision, narasi laporan, jawaban chat, dan deskripsi gambar SOP.",
    icon: Bot,
  },
  jev: {
    title: "Judgment model (Jev)",
    description:
      "Dipakai untuk kategori transaksi dan intent chat. Kalau dimatikan, LLM yang menggantikan.",
    icon: Scale,
  },
} as const;

const SOURCE_LABEL: Record<ValueSource, string> = {
  saved: "disimpan",
  env: ".env",
  default: "bawaan",
  none: "kosong",
};

function SourceBadge({ source }: { source: ValueSource }) {
  return (
    <span
      className={cn(
        "rounded-full border px-1.5 py-0.5 text-[10px] font-normal",
        source === "saved"
          ? "border-accent-text/40 bg-accent-fill/10 text-accent-text"
          : "border-border text-text-secondary",
      )}
    >
      {SOURCE_LABEL[source]}
    </span>
  );
}

function RolePanel({
  data,
  onSaved,
}: {
  data: ModelRole;
  onSaved: (next: ModelsResponse) => void;
}) {
  const info = ROLE_INFO[data.role];
  const Icon = info.icon;
  const [model, setModel] = useState(data.model_source === "saved" ? data.model : "");
  const [baseUrl, setBaseUrl] = useState(
    data.base_url_source === "saved" ? data.base_url : "",
  );
  const [apiKey, setApiKey] = useState("");
  const [enabled, setEnabled] = useState(data.enabled);
  const [options, setOptions] = useState<string[]>([]);
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [test, setTest] = useState<ConnectionTest | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    api<{ models: string[] }>(`/api/v1/settings/models/${data.role}/options`)
      .then((response) => setOptions(response.models))
      .catch(() => setOptions([]));
  }, [data.role, data.key_source]);

  async function save(changes?: Record<string, unknown>) {
    setSaving(true);
    setSaved(false);
    setError(null);
    try {
      const body = changes ?? {
        model,
        base_url: baseUrl,
        enabled,
        ...(apiKey.trim() ? { api_key: apiKey.trim() } : {}),
      };
      const next = await api<ModelsResponse>(`/api/v1/settings/models/${data.role}`, {
        method: "PUT",
        body: JSON.stringify(body),
      });
      setApiKey("");
      setSaved(true);
      onSaved(next);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal menyimpan model.");
    } finally {
      setSaving(false);
    }
  }

  async function runTest() {
    setTesting(true);
    setTest(null);
    try {
      setTest(
        await api<ConnectionTest>(`/api/v1/settings/models/${data.role}/test`, {
          method: "POST",
          body: JSON.stringify({
            model,
            base_url: baseUrl,
            ...(apiKey.trim() ? { api_key: apiKey.trim() } : {}),
          }),
        }),
      );
    } catch (err) {
      setTest({
        ok: false,
        detail: err instanceof Error ? err.message : String(err),
        model,
        latency_ms: 0,
      });
    } finally {
      setTesting(false);
    }
  }

  const listId = `models-${data.role}`;

  return (
    <Panel
      title={info.title}
      subtitle={info.description}
      actions={
        <label className="flex cursor-pointer items-center gap-2 text-xs text-text-secondary">
          <input
            type="checkbox"
            checked={enabled}
            onChange={(event) => setEnabled(event.target.checked)}
          />
          aktif
        </label>
      }
    >
      <form
        className="space-y-4 p-4"
        onSubmit={(event) => {
          event.preventDefault();
          void save();
        }}
      >
        <div>
          <label htmlFor={`${data.role}-model`} className="flex items-center gap-2 text-xs font-medium text-ink">
            <Icon className="size-3.5" /> Model <SourceBadge source={data.model_source} />
          </label>
          <input
            id={`${data.role}-model`}
            list={listId}
            placeholder={data.defaults.model}
            value={model}
            onChange={(event) => setModel(event.target.value)}
            className={INPUT}
          />
          <datalist id={listId}>
            {options.map((name) => (
              <option key={name} value={name} />
            ))}
          </datalist>
          <p className="mt-1 text-[11px] text-text-secondary">
            Sekarang: <span className="font-medium text-ink">{data.model}</span>. Kosongkan untuk pakai
            default .env (<span className="font-medium text-ink">{data.defaults.model}</span>).
          </p>
        </div>

        <div>
          <label htmlFor={`${data.role}-url`} className="flex items-center gap-2 text-xs font-medium text-ink">
            Base URL <SourceBadge source={data.base_url_source} />
          </label>
          <input
            id={`${data.role}-url`}
            placeholder={data.defaults.base_url}
            value={baseUrl}
            onChange={(event) => setBaseUrl(event.target.value)}
            className={INPUT}
          />
        </div>

        <div>
          <label htmlFor={`${data.role}-key`} className="flex items-center gap-2 text-xs font-medium text-ink">
            <KeyRound className="size-3.5" /> API key <SourceBadge source={data.key_source} />
          </label>
          <input
            id={`${data.role}-key`}
            type="password"
            autoComplete="off"
            placeholder={
              data.key_hint ? `${data.key_hint} (isi untuk mengganti)` : "belum ada key"
            }
            value={apiKey}
            onChange={(event) => setApiKey(event.target.value)}
            className={INPUT}
          />
          <p className="mt-1 text-[11px] text-text-secondary">
            Key disimpan terenkripsi dan tidak pernah ditampilkan lagi.
            {data.key_source === "saved" && data.defaults.has_env_key
              ? " Hapus key tersimpan untuk kembali ke key dari .env."
              : ""}
          </p>
        </div>

        {error ? <p className="text-xs text-rust-text">{error}</p> : null}

        {test ? (
          <div
            className={cn(
              "flex items-start gap-2 rounded-control border p-3 text-xs",
              test.ok
                ? "border-accent-text/40 bg-accent-fill/10"
                : "border-rust-text/40 bg-rust-fill/10",
            )}
          >
            {test.ok ? (
              <CheckCircle2 className="mt-0.5 size-4 text-accent-text" />
            ) : (
              <XCircle className="mt-0.5 size-4 text-rust-text" />
            )}
            <div className="space-y-0.5">
              <div className="font-medium text-ink">
                {test.ok ? "Terhubung" : "Gagal terhubung"} ·{" "}
                <span className="font-medium">{test.model}</span> · {test.latency_ms} ms
              </div>
              <div className="break-all text-text-secondary">{test.detail}</div>
            </div>
          </div>
        ) : null}

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="submit"
            disabled={saving}
            className="flex items-center gap-2 rounded-control bg-accent-fill px-4 py-2 text-sm font-semibold text-canvas disabled:opacity-60"
          >
            {saving ? <Loader2 className="size-4 animate-spin" /> : <Save className="size-4" />}
            Simpan
          </button>
          <button
            type="button"
            disabled={testing}
            onClick={() => void runTest()}
            className="flex items-center gap-2 rounded-control border border-border px-4 py-2 text-sm text-ink disabled:opacity-60"
          >
            {testing ? (
              <Loader2 className="size-4 animate-spin" />
            ) : (
              <PlugZap className="size-4" />
            )}
            Test connection
          </button>
          {data.key_source === "saved" ? (
            <button
              type="button"
              disabled={saving}
              onClick={() => void save({ clear_api_key: true })}
              className="rounded-control border border-border px-3 py-2 text-xs text-text-secondary disabled:opacity-60"
            >
              Hapus key tersimpan
            </button>
          ) : null}
          {saved ? <span className="text-xs text-accent-text">Tersimpan.</span> : null}
        </div>
      </form>
    </Panel>
  );
}

function OcrPanel({
  data,
  onSaved,
}: {
  data: ModelsResponse;
  onSaved: (next: ModelsResponse) => void;
}) {
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function choose(engine: string) {
    setSaving(true);
    setError(null);
    try {
      onSaved(
        await api<ModelsResponse>("/api/v1/settings/ocr", {
          method: "PUT",
          body: JSON.stringify({ engine }),
        }),
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal menyimpan pilihan OCR.");
    } finally {
      setSaving(false);
    }
  }

  const options = [
    {
      value: "vision",
      title: "Vision LLM",
      detail: `${data.roles.llm.model} membaca foto nota dan scan mutasi. Lebih akurat, butuh API key LLM.`,
    },
    {
      value: "rapid",
      title: "RapidOCR lokal",
      detail:
        "Dibaca di server sendiri, tanpa kirim gambar ke luar. Lebih cepat, kurang akurat.",
    },
  ];

  return (
    <Panel
      title="OCR ingestion"
      subtitle="Mesin untuk membaca foto nota dan PDF hasil scan saat upload."
    >
      <div className="grid gap-2 p-4 sm:grid-cols-2">
        {options.map((option) => (
          <button
            key={option.value}
            type="button"
            disabled={saving}
            onClick={() => void choose(option.value)}
            className={cn(
              "rounded-control border p-3 text-left text-xs transition-colors disabled:opacity-60",
              data.ocr.engine === option.value
                ? "border-accent-text bg-accent-fill/10"
                : "border-border hover:bg-surface-subtle",
            )}
          >
            <div className="mb-1 flex items-center gap-1.5 font-medium text-ink">
              <ScanText className="size-3.5" /> {option.title}
            </div>
            <div className="text-text-secondary">{option.detail}</div>
          </button>
        ))}
      </div>
      {error ? <p className="px-4 pb-3 text-xs text-rust-text">{error}</p> : null}
    </Panel>
  );
}

export function ModelSettings() {
  const [data, setData] = useState<ModelsResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    api<ModelsResponse>("/api/v1/settings/models")
      .then(setData)
      .catch((err) => setError(err instanceof Error ? err.message : "Gagal memuat model."))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  if (loading && !data) return <LoadingState />;
  if (error && !data) return <ErrorState message={error} onRetry={load} />;
  if (!data) return null;

  return (
    <div className="space-y-4">
      <div className="grid gap-4 lg:grid-cols-2">
        <RolePanel key="llm" data={data.roles.llm} onSaved={setData} />
        <RolePanel key="jev" data={data.roles.jev} onSaved={setData} />
      </div>
      <OcrPanel data={data} onSaved={setData} />
    </div>
  );
}
