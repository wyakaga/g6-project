import { CashHero } from "@/components/dasbor/CashHero";
import { ChartBulanan } from "@/components/dasbor/ChartBulanan";
import { KategoriSpend } from "@/components/dasbor/KategoriSpend";
import { RekonsiliasiCard } from "@/components/dasbor/RekonsiliasiCard";
import { PnLCard } from "@/components/dasbor/PnLCard";
import { ChatDock } from "@/components/dasbor/ChatDock";

export default function DasborPage() {
  return (
    <div className="flex h-[calc(100vh-4rem)] overflow-hidden">
      {/* Left pane: Main Dashboard body (1044px base in 1440 layout) */}
      <main
        className="flex-1 overflow-y-auto px-8 py-6 min-w-0 flex flex-col justify-between"
        aria-label="Dasbor Keuangan"
      >
        <div className="space-y-6">
          {/* Top focal zone: Cash Position Hero */}
          <CashHero />

          {/* Asymmetric 7 / 5 cards grid */}
          <div className="grid grid-cols-12 gap-6">
            {/* Left 7 cols: Charts */}
            <div className="col-span-12 xl:col-span-7 space-y-6">
              <ChartBulanan />
              <KategoriSpend />
            </div>

            {/* Right 5 cols: Reconciliation & PnL */}
            <div className="col-span-12 xl:col-span-5 space-y-6">
              <RekonsiliasiCard />
              <PnLCard />
            </div>
          </div>
        </div>

        {/* Footnote sample data notice per design.md §12 */}
        <footer className="mt-8 pt-4">
          <p className="text-[10.5px] text-text-secondary italic font-sans">
            Angka pada halaman ini adalah data contoh untuk review desain.
          </p>
        </footer>
      </main>

      {/* Vertical Pane Divider Hairline */}
      <div className="w-px bg-border flex-shrink-0" aria-hidden="true" />

      {/* Right pane: Docked Tanya Data chat panel */}
      <aside
        className="w-[396px] flex-shrink-0 h-full border-l border-border"
        aria-label="Panel Tanya Data"
      >
        <ChatDock />
      </aside>
    </div>
  );
}
