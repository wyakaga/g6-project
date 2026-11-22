export default function WorkflowPage() {
  return (
    <main className="p-8 max-w-7xl mx-auto space-y-6">
      <div>
        <h1 className="font-display text-2xl font-semibold text-ink">
          Workflow Antrean PIC
        </h1>
        <p className="text-sm text-text-secondary mt-1">
          Daftar anomali dan transaksi yang memerlukan konfirmasi dari staf keuangan
        </p>
      </div>

      <div className="bg-surface rounded-card border border-border overflow-hidden">
        <div className="p-4 border-b border-border bg-surface-subtle flex justify-between items-center">
          <span className="text-sm font-medium text-ink">
            Item Menunggu Konfirmasi (3 item)
          </span>
          <span className="text-xs text-text-secondary">
            Diurutkan berdasarkan skor keyakinan terendah
          </span>
        </div>
        <div className="p-6 text-center text-text-secondary text-sm">
          Semua antrean tinjauan PIC ditampilkan di sini.
        </div>
      </div>
    </main>
  );
}
