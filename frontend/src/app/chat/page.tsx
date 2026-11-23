"use client";

import { useEffect, useRef, useState } from "react";
import { Loader2, Plus, Send, Trash2 } from "lucide-react";

import { EmptyState, ErrorState, LoadingState, PageHeader, Panel, ProgressBar } from "@/components/ui";
import { api } from "@/lib/api";
import { angka, rupiah } from "@/lib/format";
import type { ChatMessage, ChatQuota, ChatResponse, ChatSession } from "@/lib/types";

export default function ChatPage() {
  const [sessions, setSessions] = useState<ChatSession[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [quota, setQuota] = useState<ChatQuota | null>(null);
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  function loadQuota() {
    api<ChatQuota>("/api/v1/chat/quota").then(setQuota).catch(() => undefined);
  }

  function loadSessions() {
    return api<{ sessions: ChatSession[] }>("/api/v1/chat/sessions")
      .then((result) => {
        setSessions(result.sessions);
        return result.sessions;
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : "Gagal memuat sesi chat.");
        return [];
      });
  }

  function loadSession(id: string) {
    setActiveId(id);
    setLoading(true);
    api<{ session: ChatSession; messages: ChatMessage[] }>(`/api/v1/chat/sessions/${id}`)
      .then((result) => setMessages(result.messages))
      .catch((err) => setError(err instanceof Error ? err.message : "Gagal memuat pesan."))
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    loadQuota();
    loadSessions().then((rows) => {
      const first = rows[0];
      if (first) loadSession(first.id);
      else setLoading(false);
    });
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [messages, sending]);

  async function newChat() {
    setError(null);
    try {
      const result = await api<{ session: ChatSession }>("/api/v1/chat/sessions", {
        method: "POST",
        body: JSON.stringify({ title: "Chat baru" }),
      });
      setActiveId(result.session.id);
      setMessages([]);
      await loadSessions();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal membuat sesi.");
    }
  }

  async function removeChat(id: string) {
    setError(null);
    try {
      await api(`/api/v1/chat/sessions/${id}`, { method: "DELETE" });
      const rows = await loadSessions();
      if (activeId === id) {
        const first = rows[0];
        if (first) loadSession(first.id);
        else {
          setActiveId(null);
          setMessages([]);
        }
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal menghapus sesi.");
    }
  }

  async function send(event?: React.FormEvent) {
    event?.preventDefault();
    const text = input.trim();
    if (!text || sending) return;
    setSending(true);
    setError(null);
    const optimistic: ChatMessage = {
      id: `local-${Date.now()}`,
      session_id: activeId ?? "",
      role: "user",
      content: text,
      intent: null,
      payload: null,
      tokens_in: 0,
      tokens_out: 0,
      usage_day: "",
      created_at: new Date().toISOString(),
    };
    setMessages((current) => [...current, optimistic]);
    setInput("");
    try {
      const result = await api<ChatResponse>("/api/v1/chat", {
        method: "POST",
        body: JSON.stringify({ message: text, session_id: activeId }),
      });
      if (result.quota) setQuota(result.quota);
      const sessionId = result.session_id;
      setActiveId(sessionId);
      await loadSessions();
      const detail = await api<{ messages: ChatMessage[] }>(`/api/v1/chat/sessions/${sessionId}`);
      setMessages(detail.messages);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal mengirim pesan.");
      setMessages((current) => current.filter((message) => message.id !== optimistic.id));
      setInput(text);
    } finally {
      setSending(false);
    }
  }

  const blocked = quota ? quota.daily.remaining === 0 || quota.weekly.remaining === 0 : false;

  return (
    <main className="mx-auto max-w-7xl space-y-4 px-6 py-6">
      <PageHeader
        title="Chat"
        subtitle="Hitung angka, cari aturan SOP, atau catat transaksi. Setiap percakapan tersimpan dalam sesi."
        actions={
          <button
            type="button"
            onClick={newChat}
            className="flex items-center gap-1 rounded-control bg-accent-fill px-3 py-2 text-xs font-semibold text-canvas"
          >
            <Plus className="h-3.5 w-3.5" /> Chat baru
          </button>
        }
      />

      {error ? <ErrorState message={error} /> : null}

      <div className="grid gap-4 lg:grid-cols-12">
        <Panel title={`Sesi (${sessions.length})`} className="lg:col-span-3">
          <div className="max-h-[calc(100vh-260px)] overflow-y-auto">
            {sessions.length ? (
              <ul className="divide-y divide-border">
                {sessions.map((session) => (
                  <li key={session.id} className={`group px-3 py-2 ${activeId === session.id ? "bg-surface-subtle" : ""}`}>
                    <button
                      type="button"
                      onClick={() => loadSession(session.id)}
                      className="block w-full text-left"
                    >
                      <span className="block truncate text-xs font-medium text-ink">{session.title}</span>
                      <span className="mt-0.5 block text-[10px] text-text-secondary">
                        {session.message_count} pesan · {angka(session.tokens)} token
                      </span>
                    </button>
                    <button
                      type="button"
                      onClick={() => removeChat(session.id)}
                      className="mt-1 text-[10px] text-text-secondary opacity-0 transition-opacity hover:text-rust-text group-hover:opacity-100"
                      aria-label={`Hapus ${session.title}`}
                    >
                      <Trash2 className="inline h-3 w-3" /> hapus
                    </button>
                  </li>
                ))}
              </ul>
            ) : (
              <EmptyState title="Belum ada sesi" description="Mulai chat baru." />
            )}
          </div>
        </Panel>

        <Panel className="lg:col-span-9">
          <div className="flex h-[calc(100vh-240px)] min-h-[460px] flex-col">
            <div className="flex-1 space-y-4 overflow-y-auto p-4">
              {!messages.length && !loading ? (
                <EmptyState
                  title="Tanya apa saja tentang pembukuan"
                  description='Contoh: "berapa laba bersih Januari 2026?", "biaya admin bank masuk kategori apa?", atau "catat beli kardus 175rb hari ini".'
                />
              ) : null}
              {loading ? <LoadingState /> : null}
              {messages.map((message) => {
                const payload = message.payload;
                return (
                  <div
                    key={message.id}
                    className={`flex flex-col ${message.role === "user" ? "items-end" : "items-start"}`}
                  >
                    <div
                      className={`max-w-[85%] rounded-card px-3 py-2 text-sm leading-relaxed ${
                        message.role === "user"
                          ? "bg-accent-fill text-canvas"
                          : "border border-border bg-surface-subtle text-ink"
                      }`}
                    >
                      <p className="whitespace-pre-wrap">{message.content || "…"}</p>
                      {payload?.facts ? (
                        <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 border-t border-border/60 pt-2 text-[11px]">
                          {Object.entries(payload.facts)
                            .filter(([, value]) => typeof value === "number")
                            .slice(0, 12)
                            .map(([key, value]) => (
                              <div key={key} className="flex justify-between gap-2">
                                <dt className="text-text-secondary">{key}</dt>
                                <dd className="tabular-nums">{rupiah(Number(value))}</dd>
                              </div>
                            ))}
                        </dl>
                      ) : null}
                      {payload?.citations?.length ? (
                        <ul className="mt-2 space-y-1 border-t border-border/60 pt-2 text-[11px] text-text-secondary">
                          {payload.citations.map((citation) => (
                            <li key={citation.n}>
                              [{citation.n}] {citation.title}
                              {citation.section ? ` · ${citation.section}` : ""}
                            </li>
                          ))}
                        </ul>
                      ) : null}
                      {payload?.entry ? (
                        <p className="mt-2 rounded-control border border-amber/40 bg-amber/10 px-2 py-1 text-[11px] text-amber-text">
                          Entry {payload.entry.status}: {payload.entry.description} ·{" "}
                          {rupiah(payload.entry.amount)} · {payload.entry.category ?? "tanpa kategori"}
                        </p>
                      ) : null}
                    </div>
                    <span className="mt-1 text-[10px] text-text-secondary">
                      {message.role === "user" ? "Anda" : "Asisten"}
                      {message.tokens_in + message.tokens_out
                        ? ` · ${angka(message.tokens_in + message.tokens_out)} token`
                        : ""}
                    </span>
                  </div>
                );
              })}
              {sending ? (
                <div className="flex items-center gap-2 text-xs text-text-secondary">
                  <Loader2 className="h-4 w-4 animate-spin" /> Menghitung...
                </div>
              ) : null}
              <div ref={bottomRef} />
            </div>

            <div className="border-t border-border p-3">
              {quota ? (
                <div className="mb-2 space-y-1">
                  <div className="flex items-center justify-between text-[11px] text-text-secondary">
                    <span>
                      Token hari ini {angka(quota.daily.used)} / {angka(quota.daily.limit)}
                    </span>
                    <span>{quota.daily.percent}%</span>
                  </div>
                  <ProgressBar percent={quota.daily.percent} tone={blocked ? "rust" : "accent"} />
                  <div className="flex items-center justify-between text-[10px] text-text-secondary">
                    <span>
                      Minggu ini {angka(quota.weekly.used)} / {angka(quota.weekly.limit)}
                    </span>
                    <a href="/settings" className="text-accent-text hover:underline">
                      atur kuota
                    </a>
                  </div>
                </div>
              ) : null}
              {blocked ? (
                <p className="mb-2 text-xs text-rust-text">Kuota token habis. Naikkan kuota di Settings.</p>
              ) : null}
              <form onSubmit={send} className="flex items-end gap-2">
                <textarea
                  value={input}
                  onChange={(event) => setInput(event.target.value)}
                  onKeyDown={(event) => {
                    if (event.key === "Enter" && !event.shiftKey) {
                      event.preventDefault();
                      send();
                    }
                  }}
                  rows={3}
                  disabled={sending || blocked}
                  placeholder="Tanya angka, cari SOP, atau catat transaksi..."
                  className="min-h-[76px] flex-1 resize-y rounded-control border border-border bg-surface-subtle px-3 py-2 text-sm text-ink outline-none focus:border-accent disabled:opacity-50"
                />
                <button
                  type="submit"
                  disabled={sending || blocked || !input.trim()}
                  className="rounded-control bg-accent-fill p-2.5 text-canvas disabled:opacity-40"
                  aria-label="Kirim"
                >
                  <Send className="h-4 w-4" />
                </button>
              </form>
              <p className="mt-1 text-[10px] text-text-secondary">
                Enter kirim · Shift+Enter baris baru. Hanya chat yang mengurangi kuota.
              </p>
            </div>
          </div>
        </Panel>
      </div>
    </main>
  );
}
