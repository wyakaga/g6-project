import { formatRupiah } from "@/lib/format";

interface CategoryRow {
  label: string;
  amount: number;
  barWidthPx: number;
}

const categories: CategoryRow[] = [
  { label: "Bahan Baku", amount: 18450000, barWidthPx: 320 },
  { label: "Biaya-Gaji Karyawan", amount: 9800000, barWidthPx: 170 },
  { label: "Biaya-Operasional", amount: 4120000, barWidthPx: 72 },
  { label: "Biaya-Konsumsi", amount: 2350000, barWidthPx: 41 },
  { label: "Biaya-Transportasi", amount: 1890000, barWidthPx: 33 },
  { label: "Biaya-Lainnya", amount: 4593550, barWidthPx: 80 },
];

export function KategoriSpend() {
  return (
    <div className="bg-surface rounded-card border border-border p-5">
      {/* Title */}
      <h2 className="text-[15px] font-semibold text-ink font-sans">
        Pengeluaran per kategori, Januari
      </h2>

      {/* 6 Category bars */}
      <div className="mt-4 space-y-3.5">
        {categories.map((item) => (
          <div key={item.label} className="flex items-center text-xs">
            {/* Category label */}
            <span className="w-[158px] text-[12px] text-ink truncate flex-shrink-0">
              {item.label}
            </span>

            {/* Bar & Amount */}
            <div className="flex items-center gap-2 flex-1 min-w-0">
              <div
                className="h-[14px] bg-rust rounded-[2px] flex-shrink-0"
                style={{ width: `${item.barWidthPx}px` }}
                aria-hidden="true"
              />
              <span className="text-[11px] text-text-secondary tabular-nums whitespace-nowrap">
                {formatRupiah(item.amount)}
              </span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
