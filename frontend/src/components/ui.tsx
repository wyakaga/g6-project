import { Loader2 } from "lucide-react";
import type { ReactNode } from "react";

import { statusOf } from "@/lib/format";

export function PageHeader({
  title,
  subtitle,
  actions,
}: {
  title: string;
  subtitle?: string;
  actions?: ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-4">
      <div>
        <h1 className="font-display text-2xl font-semibold text-ink">{title}</h1>
        {subtitle ? (
          <p className="mt-1 max-w-3xl text-sm text-text-secondary">{subtitle}</p>
        ) : null}
      </div>
      {actions ? <div className="flex items-center gap-2">{actions}</div> : null}
    </div>
  );
}

export function Panel({
  title,
  subtitle,
  actions,
  children,
  className = "",
}: {
  title?: string;
  subtitle?: string;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`rounded-card border border-border bg-surface ${className}`}>
      {title ? (
        <header className="flex flex-wrap items-center justify-between gap-2 border-b border-border bg-surface-subtle px-4 py-3">
          <div>
            <h2 className="text-sm font-semibold text-ink">{title}</h2>
            {subtitle ? (
              <p className="mt-0.5 text-xs text-text-secondary">{subtitle}</p>
            ) : null}
          </div>
          {actions}
        </header>
      ) : null}
      {children}
    </section>
  );
}

export function StatusBadge({ status }: { status: string | null | undefined }) {
  const tone = statusOf(status);
  return (
    <span
      className={`inline-flex items-center rounded-control border px-2 py-0.5 text-[11px] font-medium ${tone.className}`}
    >
      {tone.label}
    </span>
  );
}

export function LoadingState({ label = "Memuat data..." }: { label?: string }) {
  return (
    <div className="flex items-center gap-2 px-4 py-8 text-sm text-text-secondary">
      <Loader2 className="h-4 w-4 animate-spin" />
      {label}
    </div>
  );
}

export function ErrorState({
  message,
  onRetry,
}: {
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div className="m-4 rounded-control border border-rust/40 bg-rust-fill/10 px-4 py-3 text-sm text-rust-text">
      <p>{message}</p>
      {onRetry ? (
        <button
          type="button"
          onClick={onRetry}
          className="mt-2 rounded-control border border-rust/40 px-2 py-1 text-xs font-medium hover:bg-rust-fill/20"
        >
          Coba lagi
        </button>
      ) : null}
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description?: string;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center px-6 py-12 text-center">
      <p className="text-sm font-medium text-ink">{title}</p>
      {description ? (
        <p className="mt-1 max-w-md text-xs text-text-secondary">{description}</p>
      ) : null}
      {action ? <div className="mt-4">{action}</div> : null}
    </div>
  );
}

export function ProgressBar({
  percent,
  tone = "accent",
}: {
  percent: number;
  tone?: "accent" | "rust" | "amber";
}) {
  const color =
    tone === "rust" ? "bg-rust-fill" : tone === "amber" ? "bg-amber" : "bg-accent-fill";
  return (
    <div className="h-1.5 w-full overflow-hidden rounded-full bg-surface-subtle">
      <div
        className={`h-full rounded-full transition-all ${color}`}
        style={{ width: `${Math.max(0, Math.min(100, percent))}%` }}
      />
    </div>
  );
}

export function Stat({
  label,
  value,
  hint,
  tone = "default",
}: {
  label: string;
  value: ReactNode;
  hint?: string;
  tone?: "default" | "positive" | "negative";
}) {
  const color =
    tone === "positive" ? "text-accent-text" : tone === "negative" ? "text-rust-text" : "text-ink";
  return (
    <div className="rounded-card border border-border bg-surface px-4 py-3">
      <p className="text-[11px] uppercase tracking-wide text-text-secondary">{label}</p>
      <p className={`mt-1 font-display text-xl font-semibold tabular-nums ${color}`}>
        {value}
      </p>
      {hint ? <p className="mt-0.5 text-[11px] text-text-secondary">{hint}</p> : null}
    </div>
  );
}
