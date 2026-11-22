import { formatRupiah } from "@/lib/format";

interface PnLLine {
  label: string;
  amount: number;
  isExpense?: boolean;
}

const pnlItems: PnLLine[] = [
  { label: "Pendapatan", amount: 48235900 },
  { label: "Beban bahan baku", amount: -18450000, isExpense: true },
  { label: "Beban gaji karyawan", amount: -9800000, isExpense: true },
  { label: "Beban operasional dan lainnya", amount: -12953550, isExpense: true },
];

export function PnLCard() {
  const netIncome = 7032350;

  return (
    <div className="bg-surface rounded-card border border-border p-5">
      {/* Title */}
      <h2 className="text-[15px] font-semibold text-ink font-sans">
        Draf Laba Rugi, Januari 2026
      </h2>

      {/* Breakdown lines */}
      <div className="mt-4 space-y-3.5">
        {pnlItems.map((item) => (
          <div
            key={item.label}
            className="flex items-center justify-between text-[12px]"
          >
            <span className="text-text-secondary font-sans">{item.label}</span>
            <span
              className={`font-medium tabular-nums ${
                item.isExpense ? "text-rust-text" : "text-ink"
              }`}
            >
              {formatRupiah(item.amount)}
            </span>
          </div>
        ))}
      </div>

      {/* Hairline Divider */}
      <div className="h-px bg-border my-3.5" aria-hidden="true" />

      {/* Net profit (draft) */}
      <div className="flex items-center justify-between">
        <span className="text-[13px] font-semibold text-ink font-sans">
          Laba bersih (draf)
        </span>
        <span className="text-[14px] font-semibold text-accent-text tabular-nums">
          {formatRupiah(netIncome)}
        </span>
      </div>

      {/* Data completeness note per design.md §12 */}
      <p className="mt-3 text-[10.5px] text-text-secondary italic font-sans leading-tight">
        Kategori Biaya-Ongkir dan Biaya-Pembelian Aset belum terisi pada Januari.
      </p>
    </div>
  );
}
