export default function TracePage() {
  return (
    <main className="p-8 max-w-7xl mx-auto space-y-6">
      <div>
        <h1 className="font-display text-2xl font-semibold text-ink">
          Audit & Observabilitas Trace
        </h1>
        <p className="text-sm text-text-secondary mt-1">
          Riwayat eksekusi 9 node graph, OpenTelemetry GenAI spans, dan lineage angka
        </p>
      </div>

      <div className="bg-surface rounded-card border border-border p-6">
        <h2 className="font-display text-lg font-medium text-ink mb-4">
          Riwayat Eksekusi Pipeline
        </h2>
        <div className="text-sm text-text-secondary">
          Tabel OpenTelemetry GenAI spans dengan trace_id, duration, gate validations, dan model prompts.
        </div>
      </div>
    </main>
  );
}
