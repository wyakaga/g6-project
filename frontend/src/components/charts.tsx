import { EmptyState } from "@/components/ui";
import { periode, rupiah } from "@/lib/format";
import type { MonthlyPoint, SpendCategory } from "@/lib/types";

const WIDTH = 640;
const HEIGHT = 230;
const PAD = 54;

export function MonthlyChart({ data }: { data: MonthlyPoint[] }) {
  if (!data.length) {
    return (
      <EmptyState
        title="Belum ada tren"
        description="Closing beberapa bulan akan membentuk grafik pendapatan dan laba bersih."
      />
    );
  }

  const max = Math.max(
    ...data.flatMap((item) => [
      Math.abs(item.revenue),
      Math.abs(item.net_profit),
      1,
    ]),
  );
  const plotWidth = WIDTH - PAD * 2;
  const plotHeight = HEIGHT - PAD * 2;
  const zeroY = PAD + plotHeight / 2;
  const slot = plotWidth / Math.max(data.length, 1);
  const barWidth = Math.min(28, slot * 0.28);

  return (
    <div className="p-4">
      <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} className="h-auto w-full" role="img" aria-label="Tren pendapatan dan laba bersih">
        {[-1, 0, 1].map((tick) => {
          const y = zeroY - (tick * plotHeight) / 2;
          return (
            <g key={tick}>
              <line x1={PAD} x2={WIDTH - PAD} y1={y} y2={y} stroke="var(--color-border)" strokeWidth="1" strokeDasharray={tick === 0 ? "0" : "4 4"} />
              <text x={PAD - 8} y={y + 4} textAnchor="end" fill="var(--color-text-secondary)" fontSize="9">
                {tick === 0 ? "0" : rupiah(tick * max, { short: true })}
              </text>
            </g>
          );
        })}
        {data.map((item, index) => {
          const center = PAD + slot * index + slot / 2;
          const revenueHeight = (Math.abs(item.revenue) / max) * (plotHeight / 2);
          const profitHeight = (Math.abs(item.net_profit) / max) * (plotHeight / 2);
          return (
            <g key={item.period}>
              <rect
                x={center - barWidth - 2}
                y={item.revenue >= 0 ? zeroY - revenueHeight : zeroY}
                width={barWidth}
                height={Math.max(1, revenueHeight)}
                rx="2"
                fill="var(--color-accent-fill)"
                opacity="0.75"
              >
                <title>{`${periode(item.period)} pendapatan ${rupiah(item.revenue)}`}</title>
              </rect>
              <rect
                x={center + 2}
                y={item.net_profit >= 0 ? zeroY - profitHeight : zeroY}
                width={barWidth}
                height={Math.max(1, profitHeight)}
                rx="2"
                fill={item.net_profit >= 0 ? "var(--color-accent)" : "var(--color-rust-fill)"}
              >
                <title>{`${periode(item.period)} laba bersih ${rupiah(item.net_profit)}`}</title>
              </rect>
              <text x={center} y={HEIGHT - 12} textAnchor="middle" fill="var(--color-text-secondary)" fontSize="10">
                {periode(item.period)}
              </text>
            </g>
          );
        })}
      </svg>
      <div className="mt-2 flex gap-4 text-[11px] text-text-secondary">
        <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-accent-fill/75" /> Pendapatan</span>
        <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-accent" /> Laba bersih positif</span>
        <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-rust-fill" /> Laba bersih negatif</span>
      </div>
    </div>
  );
}

const COLORS = ["#7DA26B", "#D89B3D", "#E06A45", "#9CA69E", "#557A46", "#C98A2C", "#4F6B5A"];

export function CategoryDonut({ data }: { data: SpendCategory[] }) {
  const total = data.reduce((sum, item) => sum + item.total, 0);
  if (!total) {
    return (
      <EmptyState
        title="Belum ada pengeluaran"
        description="Komposisi kategori muncul setelah closing."
      />
    );
  }
  const top = data.slice(0, 6);
  const rest = data.slice(6).reduce((sum, item) => sum + item.total, 0);
  const slices = rest > 0 ? [...top, { category: "Lainnya", group: "unknown", total: rest, count: 0 }] : top;
  const radius = 54;
  const circumference = 2 * Math.PI * radius;
  let offset = 0;

  return (
    <div className="flex flex-col gap-4 p-4 sm:flex-row sm:items-center">
      <svg viewBox="0 0 160 160" className="h-40 w-40 flex-shrink-0" role="img" aria-label="Komposisi pengeluaran per kategori">
        <circle cx="80" cy="80" r={radius} fill="none" stroke="var(--color-surface-subtle)" strokeWidth="18" />
        {slices.map((slice, index) => {
          const fraction = slice.total / total;
          const dash = fraction * circumference;
          const element = (
            <circle
              key={slice.category}
              cx="80"
              cy="80"
              r={radius}
              fill="none"
              stroke={COLORS[index % COLORS.length]}
              strokeWidth="18"
              strokeDasharray={`${dash} ${circumference - dash}`}
              strokeDashoffset={-offset}
              transform="rotate(-90 80 80)"
            >
              <title>{`${slice.category}: ${rupiah(slice.total)}`}</title>
            </circle>
          );
          offset += dash;
          return element;
        })}
        <text x="80" y="76" textAnchor="middle" fill="var(--color-text-secondary)" fontSize="9">Total</text>
        <text x="80" y="90" textAnchor="middle" fill="var(--color-ink)" fontSize="11" fontWeight="600">{rupiah(total, { short: true })}</text>
      </svg>
      <ul className="min-w-0 flex-1 space-y-1.5 text-[11px]">
        {slices.map((slice, index) => (
          <li key={slice.category} className="flex items-center justify-between gap-3">
            <span className="flex min-w-0 items-center gap-2">
              <span className="h-2 w-2 flex-shrink-0 rounded-full" style={{ backgroundColor: COLORS[index % COLORS.length] }} />
              <span className="truncate text-ink">{slice.category}</span>
            </span>
            <span className="whitespace-nowrap tabular-nums text-text-secondary">
              {rupiah(slice.total, { short: true })} · {Math.round((slice.total / total) * 100)}%
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}
