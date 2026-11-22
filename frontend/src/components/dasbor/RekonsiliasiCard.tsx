interface SelisihCause {
  label: string;
  count: number;
}

const selisihList: SelisihCause[] = [
  { label: "Belum tercatat di rekap", count: 2 },
  { label: "Selisih nominal", count: 1 },
  { label: "Selisih tanggal", count: 1 },
  { label: "Biaya admin bank", count: 1 },
];

export function RekonsiliasiCard() {
  return (
    <div className="bg-surface rounded-card border border-border p-5">
      {/* Title */}
      <h2 className="text-[15px] font-semibold text-ink font-sans">
        Rekonsiliasi Januari 2026
      </h2>

      {/* Matched row with matcha state tick */}
      <div className="mt-4 flex items-center gap-3">
        <div className="w-[3px] h-4 bg-accent rounded-full flex-shrink-0" aria-hidden="true" />
        <span className="text-[13px] text-ink font-sans">
          Sesuai, 1.204 transaksi
        </span>
      </div>

      {/* Selisih header */}
      <div className="mt-5">
        <span className="text-[13px] font-semibold text-rust-text font-sans block">
          Selisih, 5 transaksi
        </span>

        {/* Cause rows */}
        <div className="mt-3 space-y-3.5">
          {selisihList.map((item) => (
            <div
              key={item.label}
              className="flex items-center justify-between text-[12px]"
            >
              <span className="text-text-secondary font-sans">{item.label}</span>
              <span className="text-amber-on-raised font-medium tabular-nums">
                {item.count}
              </span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
