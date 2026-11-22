import { formatRupiah } from "@/lib/format";

export function CashHero() {
  return (
    <section aria-label="Ringkasan posisi kas">
      {/* 3 Metric columns */}
      <div className="flex items-baseline justify-between gap-6">
        <div>
          <span className="text-[12px] text-text-secondary font-sans block">
            Saldo akhir, semua rekening, Januari 2026
          </span>
          <div className="mt-1 font-display text-[40px] font-semibold text-ink tracking-tight tabular-nums leading-none">
            {formatRupiah(8134756)}
          </div>
        </div>

        <div className="flex items-baseline gap-12">
          <div>
            <span className="text-[12px] text-text-secondary font-sans block">
              Uang masuk, Januari
            </span>
            <div className="mt-1 font-display text-[24px] font-semibold text-accent-text tracking-tight tabular-nums leading-none">
              {formatRupiah(48235900)}
            </div>
          </div>

          <div>
            <span className="text-[12px] text-text-secondary font-sans block">
              Uang keluar, Januari
            </span>
            <div className="mt-1 font-display text-[24px] font-semibold text-rust-text tracking-tight tabular-nums leading-none">
              {formatRupiah(41203550)}
            </div>
          </div>
        </div>
      </div>

      {/* Hero Hairline */}
      <div className="h-px bg-border my-4" aria-hidden="true" />

      {/* Filter and account selector bar */}
      <div className="flex items-center justify-end gap-2">
        {/* Period selector */}
        <button
          type="button"
          aria-label="Pilih periode keuangan aktif"
          className="h-7 px-3 rounded-control bg-surface-raised text-ink text-[12px] font-medium flex items-center gap-1.5 transition-colors hover:bg-surface-subtle"
        >
          Periode Januari 2026
        </button>

        {/* Account chips */}
        <AccountChip label="BRI" active={false} />
        <AccountChip label="BNI" active={true} />
        <AccountChip label="Bank Jago" active={false} />
        <AccountChip label="Kas Operasional" active={false} />
      </div>
    </section>
  );
}

function AccountChip({ label, active }: { label: string; active: boolean }) {
  // TODO: wire to account filter state
  return (
    <button
      type="button"
      aria-pressed={active}
      aria-label={`Filter rekening ${label}`}
      className={`relative h-7 px-3 rounded-control text-[11px] font-medium transition-colors ${
        active
          ? "bg-surface-subtle text-ink border-l-[3px] border-accent pl-[9px]"
          : "bg-surface-raised text-text-secondary hover:text-ink"
      }`}
    >
      {label}
    </button>
  );
}
