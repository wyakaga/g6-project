interface MonthData {
  month: string;
  masukPx: number;
  keluarPx: number;
}

const monthlyData: MonthData[] = [
  { month: "Jan", masukPx: 42, keluarPx: 33 },
  { month: "Feb", masukPx: 51, keluarPx: 39 },
  { month: "Mar", masukPx: 45, keluarPx: 36 },
  { month: "Apr", masukPx: 57, keluarPx: 42 },
  { month: "Mei", masukPx: 63, keluarPx: 45 },
  { month: "Jun", masukPx: 54, keluarPx: 41 },
  { month: "Jul", masukPx: 66, keluarPx: 47 },
  { month: "Agu", masukPx: 60, keluarPx: 44 },
  { month: "Sep", masukPx: 69, keluarPx: 50 },
  { month: "Okt", masukPx: 75, keluarPx: 54 },
  { month: "Nov", masukPx: 81, keluarPx: 57 },
  { month: "Des", masukPx: 87, keluarPx: 60 },
];

export function ChartBulanan() {
  return (
    <div className="bg-surface rounded-card border border-border p-5">
      {/* Title */}
      <h2 className="text-[15px] font-semibold text-ink font-sans">
        Uang masuk dan uang keluar, per bulan
      </h2>

      {/* Legend */}
      <div className="flex items-center gap-6 mt-2 text-[11px] text-text-secondary">
        <div className="flex items-center gap-1.5">
          <span className="w-2 h-2 rounded-full bg-accent-text" aria-hidden="true" />
          <span>Uang masuk</span>
        </div>
        <div className="flex items-center gap-1.5">
          <span className="w-2 h-2 rounded-full bg-rust" aria-hidden="true" />
          <span>Uang keluar</span>
        </div>
      </div>

      {/* Chart container */}
      <div className="relative mt-5 pt-2">
        {/* Y Axis labels and grid lines container */}
        <div className="relative h-[126px] ml-9 mr-1">
          {/* Grid line 40jt (top) */}
          <div className="absolute top-0 inset-x-0 flex items-center">
            <span className="absolute -left-9 text-[10px] text-text-secondary tabular-nums -translate-y-1/2">
              40jt
            </span>
            <div className="w-full h-px bg-border" aria-hidden="true" />
          </div>

          {/* Grid line 20jt (mid) */}
          <div className="absolute top-[60px] inset-x-0 flex items-center">
            <span className="absolute -left-9 text-[10px] text-text-secondary tabular-nums -translate-y-1/2">
              20jt
            </span>
            <div className="w-full h-px bg-border" aria-hidden="true" />
          </div>

          {/* Baseline 0 (bottom) */}
          <div className="absolute top-[120px] inset-x-0 flex items-center">
            <span className="absolute -left-9 text-[10px] text-text-secondary tabular-nums -translate-y-1/2">
              0
            </span>
            <div className="w-full h-px bg-border" aria-hidden="true" />
          </div>

          {/* Month bars aligned to baseline */}
          <div className="absolute inset-x-0 top-0 h-[120px] flex justify-between items-end px-2">
            {monthlyData.map((d) => (
              <div
                key={d.month}
                className="flex flex-col items-center"
                style={{ width: "30px" }}
              >
                <div className="flex items-end gap-[2px] h-[120px]">
                  {/* Uang Masuk bar */}
                  <div
                    className="w-[14px] bg-accent-text rounded-t-[2px] transition-all"
                    style={{ height: `${d.masukPx}px` }}
                    title={`${d.month}: Uang Masuk`}
                  />
                  {/* Uang Keluar bar */}
                  <div
                    className="w-[14px] bg-rust rounded-t-[2px] transition-all"
                    style={{ height: `${d.keluarPx}px` }}
                    title={`${d.month}: Uang Keluar`}
                  />
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Month labels under baseline */}
        <div className="ml-9 mr-1 px-2 flex justify-between mt-1.5">
          {monthlyData.map((d) => (
            <span
              key={d.month}
              className="text-[10px] text-text-secondary text-center"
              style={{ width: "30px" }}
            >
              {d.month}
            </span>
          ))}
        </div>
      </div>
    </div>
  );
}
