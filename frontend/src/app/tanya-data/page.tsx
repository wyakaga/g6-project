"use client";

import { useEffect, useRef, useState } from "react";
import { Check, Copy, FileText, Loader2, Paperclip, Send, Upload, X } from "lucide-react";
import { formatRupiah } from "@/lib/format";

interface ChatMessage {
  id: string;
  sender: "user" | "assistant";
  text?: string;
  jsonData?: Record<string, unknown> | null;
  fileName?: string;
  timestamp: string;
}

export default function TanyaDataPage() {
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [inputVal, setInputVal] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [copied, setCopied] = useState(false);
  const [inspectedData, setInspectedData] = useState<Record<string, unknown> | null>(null);
  const [inspectedFileName, setInspectedFileName] = useState<string>("");
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: "welcome",
      sender: "assistant",
      text: "Halo! Lampirkan gambar struk atau file dokumen (PDF/Excel), lalu tekan Enter untuk mengekstrak datanya ke format JSON.",
      timestamp: "Sekarang",
    },
  ]);

  const fileInputRef = useRef<HTMLInputElement>(null);
  const chatBottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    chatBottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isLoading]);

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      setSelectedFile(file);
    }
  };

  const handleRemoveFile = () => {
    setSelectedFile(null);
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
  };

  const triggerFileInput = () => {
    fileInputRef.current?.click();
  };

  const handleCopyJson = () => {
    if (!inspectedData) return;
    navigator.clipboard.writeText(JSON.stringify(inspectedData, null, 2));
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const handleSubmit = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    if (isLoading) return;

    const trimmedInput = inputVal.trim();
    if (!selectedFile && !trimmedInput) return;

    const now = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    const currentFile = selectedFile;
    const currentInput = trimmedInput;

    // Tambah pesan user ke riwayat chat
    const userMsg: ChatMessage = {
      id: `user-${Date.now()}`,
      sender: "user",
      text: currentInput || `Proses file: ${currentFile?.name}`,
      fileName: currentFile?.name,
      timestamp: now,
    };
    setMessages((prev) => [...prev, userMsg]);

    setInputVal("");
    setIsLoading(true);

    const apiBaseUrl = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

    try {
      if (currentFile) {
        // Kirim file ke document_processor via backend endpoint
        const formData = new FormData();
        formData.append("file", currentFile);

        const res = await fetch(`${apiBaseUrl}/api/v1/ingest/upload`, {
          method: "POST",
          body: formData,
        });

        if (!res.ok) {
          const errData = await res.json().catch(() => ({ detail: "Gagal memproses file." }));
          throw new Error(errData.detail || `Server error: ${res.status}`);
        }

        const result = (await res.json()) as { data?: Record<string, unknown> };
        const extractedJson = (result.data || result) as Record<string, unknown>;

        // Simpan data di panel pemeriksa kanan
        setInspectedData(extractedJson);
        setInspectedFileName(currentFile.name);

        // Tambah balasan assistant dengan JSON hasil ekstraksi
        const assistantMsg: ChatMessage = {
          id: `assistant-${Date.now()}`,
          sender: "assistant",
          text: `Hasil ekstraksi JSON dari file "${currentFile.name}":`,
          jsonData: extractedJson,
          fileName: currentFile.name,
          timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
        };
        setMessages((prev) => [...prev, assistantMsg]);
        handleRemoveFile();
      } else {
        // Jika hanya teks tanpa file, kirim ke chat API
        const res = await fetch(`${apiBaseUrl}/api/v1/chat/`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ message: currentInput }),
        });

        if (!res.ok) {
          throw new Error(`Chat API error: ${res.status}`);
        }

        const data = (await res.json()) as { answer?: string };
        const assistantMsg: ChatMessage = {
          id: `assistant-${Date.now()}`,
          sender: "assistant",
          text: data.answer || "Permintaan telah diproses.",
          timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
        };
        setMessages((prev) => [...prev, assistantMsg]);
      }
    } catch (err: unknown) {
      const errorText = err instanceof Error ? err.message : "Terjadi kesalahan.";
      const errMsg: ChatMessage = {
        id: `err-${Date.now()}`,
        sender: "assistant",
        text: `Error saat memproses: ${errorText}`,
        timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
      };
      setMessages((prev) => [...prev, errMsg]);
    } finally {
      setIsLoading(false);
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  };

  return (
    <main className="p-6 max-w-7xl mx-auto h-[calc(100vh-4rem)] flex gap-6 font-sans">
      {/* Hidden File Input */}
      <input
        ref={fileInputRef}
        type="file"
        accept="image/*,.pdf,.csv,.xlsx,.xls,.txt"
        onChange={handleFileChange}
        className="hidden"
      />

      {/* 40% Chat Conversation */}
      <section className="w-2/5 flex flex-col bg-surface rounded-card border border-border overflow-hidden">
        {/* Header */}
        <div className="p-4 border-b border-border flex items-center justify-between">
          <div className="flex items-center space-x-2">
            <span className="w-2 h-2 rounded-full bg-accent" />
            <h1 className="font-display text-base font-semibold text-ink">
              Tanya Data
            </h1>
          </div>
          <span className="text-xs text-text-secondary">
            Universal OCR & Document Processor
          </span>
        </div>

        {/* Message Feed */}
        <div className="flex-1 p-4 overflow-y-auto space-y-4 text-sm">
          {messages.map((msg) => (
            <div
              key={msg.id}
              className={`flex flex-col ${msg.sender === "user" ? "items-end" : "items-start"}`}
            >
              <div
                className={`max-w-[90%] p-3.5 rounded-card text-xs leading-relaxed ${
                  msg.sender === "user"
                    ? "bg-accent-text text-canvas font-medium"
                    : "bg-surface-raised border border-border text-ink"
                }`}
              >
                {msg.text && <p className="whitespace-pre-wrap">{msg.text}</p>}

                {msg.jsonData && (
                  <div className="mt-2.5">
                    <pre className="p-2.5 bg-surface-subtle border border-border rounded-control overflow-x-auto text-[11px] font-mono text-ink max-h-60 leading-normal">
                      <code>{JSON.stringify(msg.jsonData, null, 2)}</code>
                    </pre>
                    <button
                      type="button"
                      onClick={() => {
                        setInspectedData(msg.jsonData ?? null);
                        if (msg.fileName) setInspectedFileName(msg.fileName);
                      }}
                      className="mt-1.5 text-[10.5px] text-accent hover:underline flex items-center gap-1 font-sans"
                    >
                      Buka di Panel Pemeriksa &rarr;
                    </button>
                  </div>
                )}
              </div>
              <span className="text-[10px] text-text-secondary mt-1 px-1">
                {msg.timestamp}
              </span>
            </div>
          ))}

          {isLoading && (
            <div className="flex items-center gap-2 text-xs text-text-secondary italic bg-surface-raised p-3 rounded-card border border-border max-w-[85%]">
              <Loader2 className="w-4 h-4 animate-spin text-accent" />
              <span>Memproses file dengan AI (Netra Vision / OCR)...</span>
            </div>
          )}

          <div ref={chatBottomRef} />
        </div>

        {/* Composer */}
        <form onSubmit={handleSubmit} className="p-4 border-t border-border bg-surface-subtle">
          {selectedFile && (
            <div className="mb-2 flex items-center justify-between bg-surface px-3 py-1.5 rounded-control border border-accent text-xs text-ink">
              <div className="flex items-center space-x-2 truncate">
                <FileText className="w-4 h-4 text-accent flex-shrink-0" />
                <span className="truncate font-medium">{selectedFile.name}</span>
                <span className="text-[10.5px] text-text-secondary">
                  ({(selectedFile.size / 1024).toFixed(1)} KB)
                </span>
              </div>
              <button
                type="button"
                onClick={handleRemoveFile}
                className="text-text-secondary hover:text-ink ml-2 flex-shrink-0"
                aria-label="Hapus file"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            </div>
          )}

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={triggerFileInput}
              className="p-2 rounded-control border border-border bg-surface hover:bg-surface-raised text-text-secondary hover:text-ink transition-colors flex-shrink-0"
              title="Tambah file struk atau dokumen"
              aria-label="Tambah file struk atau dokumen"
            >
              <Paperclip className="w-4 h-4" />
            </button>
            <input
              type="text"
              value={inputVal}
              onChange={(e) => setInputVal(e.target.value)}
              onKeyDown={handleKeyDown}
              disabled={isLoading}
              placeholder={selectedFile ? "Tekan Enter untuk memproses file ini..." : "Tanya atau lampirkan file..."}
              className="flex-1 px-3 py-2 bg-surface rounded-control border border-border text-ink text-sm placeholder:text-text-secondary focus:outline-none focus:border-accent disabled:opacity-50"
            />
            <button
              type="submit"
              disabled={isLoading || (!selectedFile && !inputVal.trim())}
              className="p-2 rounded-control bg-accent-text text-canvas hover:opacity-90 disabled:opacity-40 transition-opacity flex-shrink-0"
              aria-label="Kirim"
            >
              <Send className="w-4 h-4" />
            </button>
          </div>
          <div className="text-[11px] text-text-secondary mt-1">
            Tekan <kbd className="px-1 py-0.5 bg-surface border border-border rounded text-[10px]">Enter</kbd> untuk memproses file dan menghasilkan JSON
          </div>
        </form>
      </section>

      {/* 60% File Inspector */}
      <section className="w-3/5 bg-surface rounded-card border border-border p-6 flex flex-col overflow-hidden">
        <div className="flex items-center justify-between pb-4 border-b border-border flex-shrink-0">
          <div>
            <h2 className="font-display text-lg font-medium text-ink">
              Pemeriksa File & Skema JSON
            </h2>
            <p className="text-xs text-text-secondary mt-0.5">
              {inspectedFileName
                ? `Menampilkan data JSON dari: ${inspectedFileName}`
                : "Pratinjau data tabular, validasi tipe kolom, dan ekstraksi JSON"}
            </p>
          </div>

          {inspectedData && (
            <button
              type="button"
              onClick={handleCopyJson}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-control bg-surface-raised hover:bg-surface-subtle border border-border text-xs text-ink transition-colors font-medium"
            >
              {copied ? (
                <>
                  <Check className="w-3.5 h-3.5 text-accent" />
                  <span>Tersalin!</span>
                </>
              ) : (
                <>
                  <Copy className="w-3.5 h-3.5 text-text-secondary" />
                  <span>Salin JSON</span>
                </>
              )}
            </button>
          )}
        </div>

        {/* Isi File Inspector */}
        <div className="flex-1 overflow-y-auto mt-4 min-h-0">
          {inspectedData ? (
            <div className="space-y-4">
              {/* Highlight summary jika struk */}
              {inspectedData.Store !== undefined && (
                <div className="grid grid-cols-3 gap-3 p-3.5 bg-surface-subtle border border-border rounded-control text-xs">
                  <div>
                    <span className="text-text-secondary text-[11px]">Toko / Merchant</span>
                    <p className="font-semibold text-ink mt-0.5">
                      {typeof inspectedData.Store === "string" ? inspectedData.Store : "-"}
                    </p>
                  </div>
                  <div>
                    <span className="text-text-secondary text-[11px]">Tanggal</span>
                    <p className="font-semibold text-ink mt-0.5">
                      {typeof inspectedData.Date === "string" ? inspectedData.Date : "-"}
                    </p>
                  </div>
                  <div>
                    <span className="text-text-secondary text-[11px]">Total Transaksi</span>
                    <p className="font-semibold text-accent mt-0.5 font-mono">
                      {inspectedData.Total
                        ? formatRupiah(inspectedData.Total as number | string)
                        : "-"}
                    </p>
                  </div>
                </div>
              )}

              {/* JSON Code Viewer */}
              <div className="relative">
                <pre className="p-4 bg-surface-subtle border border-border rounded-control text-xs font-mono text-ink overflow-x-auto leading-relaxed">
                  <code>{JSON.stringify(inspectedData, null, 2)}</code>
                </pre>
              </div>
            </div>
          ) : (
            <div
              onClick={triggerFileInput}
              className="h-full border border-dashed border-border rounded-control flex flex-col items-center justify-center p-8 text-center cursor-pointer hover:border-accent transition-colors"
            >
              <div className="w-12 h-12 mx-auto rounded-full bg-surface-raised flex items-center justify-center text-text-secondary mb-3">
                <Upload className="w-6 h-6" />
              </div>
              <p className="text-sm text-ink font-medium">
                Belum ada data JSON yang diekstrak
              </p>
              <p className="text-xs text-text-secondary mt-1 max-w-sm">
                Unggah struk belanja (gambar JPG/PNG) atau dokumen (PDF/Excel), lalu tekan Enter di chat untuk menampilkan hasil JSON di sini.
              </p>
            </div>
          )}
        </div>
      </section>
    </main>
  );
}
