export default function CapturePage() {
  return (
    <main className="p-8 max-w-5xl mx-auto space-y-6">
      <div>
        <h1 className="font-display text-2xl font-semibold text-ink">
          Capture & Ingest
        </h1>
        <p className="text-sm text-text-secondary mt-1">
          Unggah Cash Report (XLSX, CSV) dan rekening koran mutasi bank (PDF)
        </p>
      </div>

      <div className="border-2 border-dashed border-border-strong rounded-card p-12 text-center bg-surface hover:bg-surface-raised transition-colors">
        <p className="text-base text-ink font-medium">
          Seret file XLSX, XLS, CSV, atau PDF ke sini
        </p>
        <p className="text-xs text-text-secondary mt-2">
          Mendukung format Cash Report internal dan rekening koran mutasi bank
        </p>
        <button
          type="button"
          className="mt-6 px-4 py-2 bg-accent-fill text-canvas font-medium text-sm rounded-control hover:opacity-90 transition-opacity"
        >
          Pilih File dari Komputer
        </button>
      </div>
    </main>
  );
}
