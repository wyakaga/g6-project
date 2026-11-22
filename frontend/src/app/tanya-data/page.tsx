export default function TanyaDataPage() {
  return (
    <main className="p-6 max-w-7xl mx-auto h-[calc(100vh-4rem)] flex gap-6">
      {/* 40% Chat Conversation */}
      <section className="w-2/5 flex flex-col bg-surface rounded-card border border-border overflow-hidden">
        <div className="p-4 border-b border-border flex items-center justify-between">
          <div className="flex items-center space-x-2">
            <span className="w-2 h-2 rounded-full bg-accent" />
            <h1 className="font-display text-base font-semibold text-ink">
              Tanya Data
            </h1>
          </div>
          <span className="text-xs text-text-secondary">
            Jawaban merujuk file aktif
          </span>
        </div>

        <div className="flex-1 p-4 overflow-y-auto space-y-4 text-sm">
          <div className="bg-surface-raised p-3 rounded-card text-ink">
            Halo! Saya dapat membantu menjawab pertanyaan keuangan berbasis data Cash Report yang diunggah.
          </div>
        </div>

        <div className="p-4 border-t border-border bg-surface-subtle">
          <input
            type="text"
            placeholder="Tanya soal data yang diunggah..."
            className="w-full px-3 py-2 bg-surface rounded-control border border-border text-ink text-sm placeholder:text-text-secondary focus:outline-none focus:border-accent"
          />
          <div className="text-[11px] text-text-secondary mt-1">
            Enter untuk kirim, Shift+Enter untuk baris baru
          </div>
        </div>
      </section>

      {/* 60% File Inspector */}
      <section className="w-3/5 bg-surface rounded-card border border-border p-6 flex flex-col justify-between">
        <div>
          <h2 className="font-display text-lg font-medium text-ink mb-2">
            Pemeriksa File & Skema
          </h2>
          <p className="text-xs text-text-secondary">
            Pratinjau data tabular, validasi tipe kolom, dan ringkasan nilai kosong
          </p>
        </div>
        <div className="flex-1 my-6 border border-dashed border-border rounded-control flex items-center justify-center text-text-secondary text-sm">
          Belum ada file aktif yang dipilih untuk pratinjau tabel.
        </div>
      </section>
    </main>
  );
}
