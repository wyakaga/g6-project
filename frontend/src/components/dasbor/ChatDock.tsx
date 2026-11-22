"use client";

import { useState } from "react";

export function ChatDock() {
  const [inputVal, setInputVal] = useState("");

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    // Static slice: non-functional form submission placeholder
  };

  const handlePromptClick = (prompt: string) => {
    setInputVal(prompt);
  };

  return (
    <div className="flex flex-col h-full bg-surface p-6 font-sans">
      {/* Dock Header */}
      <div className="flex-shrink-0 pb-3 border-b border-border">
        <div className="flex items-center gap-2">
          <span className="w-2 h-2 rounded-full bg-accent" aria-hidden="true" />
          <h2 className="font-display text-[18px] font-semibold text-ink">
            Tanya Data
          </h2>
        </div>
        <p className="text-[11px] text-text-secondary mt-1">
          Jawaban merujuk pada file yang diunggah
        </p>
      </div>

      {/* Message conversation history */}
      <div className="flex-1 overflow-y-auto py-4 space-y-5 pr-1 min-h-0 text-[12.5px] leading-relaxed">
        {/* A1 */}
        <div className="space-y-1">
          <p className="text-ink">
            Total uang masuk Januari adalah Rp48.235.900, terdiri dari 214 transaksi masuk.
          </p>
          <div className="flex items-center justify-between text-[10.5px]">
            <span className="text-accent-text font-medium">
              dari Cash Report BNI, baris 6 sampai 240
            </span>
            <span className="text-text-secondary tabular-nums">14.02</span>
          </div>
        </div>

        {/* U1 */}
        <div className="flex justify-end">
          <div className="bg-surface-raised border-l-[3px] border-accent pl-3 pr-3.5 py-2 rounded-[20px] max-w-[85%] text-ink">
            Pengeluaran terbesar bulan ini?
          </div>
        </div>

        {/* A2 */}
        <div className="space-y-1">
          <p className="text-ink">
            Pengeluaran terbesar adalah Bahan Baku, Rp18.450.000 (45 persen dari total keluar). 5 selisih masih menunggu rekonsiliasi.
          </p>
          <div className="flex items-center justify-between text-[10.5px]">
            <span className="text-accent-text font-medium">
              dari rekap kategori Cash Report BNI
            </span>
            <span className="text-text-secondary tabular-nums">14.04</span>
          </div>
        </div>

        {/* A3 */}
        <div className="space-y-1">
          <p className="text-ink">
            Rekonsiliasi menemukan 5 selisih. Dua transaksi bank belum tercatat di rekap internal.
          </p>
          <div className="flex items-center justify-between text-[10.5px]">
            <span className="text-accent-text font-medium">
              dari mutasi BNI, baris 12 sampai 30
            </span>
            <span className="text-text-secondary tabular-nums">14.06</span>
          </div>
        </div>

        {/* U2 */}
        <div className="flex justify-end">
          <div className="bg-surface-raised border-l-[3px] border-accent pl-3 pr-3.5 py-2 rounded-[20px] max-w-[85%] text-ink">
            Buatkan draf koreksinya
          </div>
        </div>

        {/* A4 */}
        <div className="space-y-1">
          <p className="text-ink">
            Draf koreksi: tambahkan dua transaksi dari mutasi, perbaiki nominal yang selisih Rp3.500, dan tandai satu tanggal yang salah catat.
          </p>
          <div className="flex items-center justify-between text-[10.5px]">
            <span className="text-amber-on-raised font-medium">
              draf menunggu tinjauan admin
            </span>
            <span className="text-text-secondary tabular-nums">14.08</span>
          </div>
        </div>

        {/* Streaming Status */}
        <div className="pt-2 space-y-1.5">
          <p className="text-[12px] text-amber-on-raised italic font-sans">
            Menyiapkan draf koreksi, baris 12 sampai 30
          </p>
          <div className="h-[2px] w-full bg-border rounded-full overflow-hidden" aria-hidden="true">
            <div className="h-full bg-accent-text rounded-full w-[60%]" />
          </div>
        </div>
      </div>

      {/* Suggested quick prompt pills */}
      <div className="flex-shrink-0 pt-2 pb-3 flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => handlePromptClick("Ringkasan kas")}
          className="h-7 px-3 rounded-full bg-surface-raised text-ink text-[10.5px] hover:bg-surface-subtle transition-colors"
        >
          Ringkasan kas
        </button>
        <button
          type="button"
          onClick={() => handlePromptClick("Cek selisih")}
          className="h-7 px-3 rounded-full bg-surface-raised text-ink text-[10.5px] hover:bg-surface-subtle transition-colors"
        >
          Cek selisih
        </button>
        <button
          type="button"
          onClick={() => handlePromptClick("Laba rugi")}
          className="h-7 px-3 rounded-full bg-surface-raised text-ink text-[10.5px] hover:bg-surface-subtle transition-colors"
        >
          Laba rugi
        </button>
      </div>

      {/* Composer Input */}
      <div className="flex-shrink-0">
        <form
          onSubmit={handleSubmit}
          className="h-12 bg-surface-raised border border-border-strong rounded-[14px] px-3.5 flex items-center justify-between gap-2 focus-within:border-accent-text transition-colors"
        >
          <label htmlFor="dock-chat-input" className="sr-only">
            Tanya data yang diunggah
          </label>
          <input
            id="dock-chat-input"
            type="text"
            value={inputVal}
            onChange={(e) => setInputVal(e.target.value)}
            placeholder="Tanya apa saja soal data ini"
            className="w-full bg-transparent text-[12.5px] text-ink placeholder:text-text-secondary focus:outline-none"
          />
          <button
            type="submit"
            className="h-8 px-3 rounded-full bg-accent-text text-canvas font-semibold text-[11px] flex-shrink-0 hover:opacity-90 transition-opacity"
          >
            Kirim
          </button>
        </form>
        <span className="block mt-1 text-[10.5px] text-text-secondary">
          Enter untuk kirim, Shift+Enter untuk baris baru
        </span>
      </div>
    </div>
  );
}
