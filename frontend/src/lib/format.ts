export function rupiah(
  value: number | null | undefined,
  options?: { sign?: boolean; short?: boolean },
): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  const abs = Math.abs(value);
  if (options?.short) {
    if (abs >= 1_000_000_000)
      return `${value < 0 ? "-" : ""}Rp${(abs / 1_000_000_000).toFixed(1).replace(".", ",")} M`;
    if (abs >= 1_000_000)
      return `${value < 0 ? "-" : ""}Rp${(abs / 1_000_000).toFixed(1).replace(".", ",")} jt`;
    if (abs >= 1_000)
      return `${value < 0 ? "-" : ""}Rp${(abs / 1_000).toFixed(0)} rb`;
  }
  const prefix = value < 0 ? "-" : options?.sign && value > 0 ? "+" : "";
  return `${prefix}Rp${new Intl.NumberFormat("id-ID").format(abs)}`;
}

export function formatRupiah(amount: number | string, includeDecimals = false): string {
  const value = typeof amount === "string" ? Number.parseFloat(amount) : amount;
  if (Number.isNaN(value)) return "Rp0";
  if (!includeDecimals) return rupiah(value);
  const prefix = value < 0 ? "-" : "";
  return `${prefix}Rp${new Intl.NumberFormat("id-ID", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(Math.abs(value))}`;
}

export function angka(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return new Intl.NumberFormat("id-ID").format(value);
}

export function persen(value: number | null | undefined, digits = 0): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return `${(value * 100).toFixed(digits).replace(".", ",")}%`;
}

const MONTHS = [
  "Jan",
  "Feb",
  "Mar",
  "Apr",
  "Mei",
  "Jun",
  "Jul",
  "Agu",
  "Sep",
  "Okt",
  "Nov",
  "Des",
];

export function tanggal(
  value: string | null | undefined,
  style: "short" | "long" = "short",
): string {
  if (!value) return "—";
  const parts = value.slice(0, 10).split("-");
  if (parts.length !== 3) return value;
  const label = `${Number(parts[2])} ${MONTHS[Number(parts[1]) - 1] ?? parts[1]} ${parts[0]}`;
  return style === "long"
    ? label
    : `${Number(parts[2])} ${MONTHS[Number(parts[1]) - 1] ?? parts[1]}`;
}

export function waktu(
  value: string | null | undefined,
  style: "short" | "long" = "long",
): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return tanggal(value, style);
  const parts = new Intl.DateTimeFormat("en-GB", {
    timeZone: "Asia/Jakarta",
    day: "numeric",
    month: "numeric",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).formatToParts(date);
  const get = (type: string) => parts.find((part) => part.type === type)?.value ?? "";
  const day = Number(get("day"));
  const month = MONTHS[Number(get("month")) - 1] ?? get("month");
  const year = get("year");
  const clock = `${get("hour")}:${get("minute")}`;
  const label = style === "long" ? `${day} ${month} ${year}` : `${day} ${month}`;
  return `${label} · ${clock} WIB`;
}

export function periode(value: string | null | undefined): string {
  if (!value) return "—";
  const [year, month] = value.split("-");
  return `${MONTHS[Number(month) - 1] ?? month} ${year}`;
}

export function bytes(value: number | null | undefined): string {
  if (!value) return "—";
  if (value >= 1_000_000) return `${(value / 1_000_000).toFixed(1)} MB`;
  if (value >= 1_000) return `${(value / 1_000).toFixed(0)} KB`;
  return `${value} B`;
}

export function durasi(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  if (value < 1000) return `${Math.round(value)} ms`;
  if (value < 60_000) return `${(value / 1000).toFixed(1)} s`;
  return `${Math.floor(value / 60_000)} m ${Math.round((value % 60_000) / 1000)} s`;
}

export const STATUS: Record<string, { label: string; className: string }> = {
  draft: {
    label: "draft",
    className: "bg-amber/15 text-amber-text border-amber/30",
  },
  possible_duplicate: {
    label: "kemungkinan duplikat",
    className: "bg-rust-fill/15 text-rust-text border-rust/30",
  },
  confirmed: {
    label: "terkonfirmasi",
    className: "bg-accent-fill/15 text-accent-text border-accent/30",
  },
  rejected: {
    label: "ditolak",
    className: "bg-surface-subtle text-text-secondary border-border",
  },
  final: {
    label: "final",
    className: "bg-accent-fill/15 text-accent-text border-accent/30",
  },
  waiting_review: {
    label: "menunggu tinjauan",
    className: "bg-amber/15 text-amber-text border-amber/30",
  },
  failed: {
    label: "invarian gagal",
    className: "bg-rust-fill/15 text-rust-text border-rust/30",
  },
  incomplete: {
    label: "belum lengkap",
    className: "bg-surface-subtle text-text-secondary border-border",
  },
  none: {
    label: "belum ada closing",
    className: "bg-surface-subtle text-text-secondary border-border",
  },
  done: {
    label: "selesai",
    className: "bg-accent-fill/15 text-accent-text border-accent/30",
  },
  paused: {
    label: "menunggu PIC",
    className: "bg-amber/15 text-amber-text border-amber/30",
  },
  running: {
    label: "berjalan",
    className: "bg-accent-fill/15 text-accent-text border-accent/30",
  },
  queued: {
    label: "antre",
    className: "bg-surface-subtle text-text-secondary border-border",
  },
};

export function statusOf(value: string | null | undefined): {
  label: string;
  className: string;
} {
  return STATUS[value ?? "none"] ?? STATUS.none ?? { label: "—", className: "" };
}
