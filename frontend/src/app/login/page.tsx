"use client";

import { useEffect, useState } from "react";

const API_BASE = (process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

export default function LoginPage() {
  const [password, setPassword] = useState("");
  const [email, setEmail] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    fetch(`${API_BASE}/api/v1/auth/me`, { credentials: "include" })
      .then((response) => {
        if (response.ok) window.location.href = "/dashboard";
      })
      .catch(() => undefined);
  }, []);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const response = await fetch(`${API_BASE}/api/v1/auth/login`, {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ password, email: email.trim() || undefined }),
      });
      if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        throw new Error(body.detail || "Password salah.");
      }
      window.location.href = "/dashboard";
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal masuk.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="flex min-h-[calc(100vh-4rem)] items-center justify-center px-6">
      <form
        onSubmit={submit}
        className="w-full max-w-sm rounded-card border border-border bg-surface p-6"
      >
        <h1 className="font-display text-xl font-semibold text-ink">Masuk</h1>
        <p className="mt-1 text-xs text-text-secondary">
          Gunakan akun reviewer/data steward dari create_user, atau password environment.
        </p>
        <label className="mt-4 block text-xs font-medium text-ink" htmlFor="email">
          Email (opsional)
        </label>
        <input
          id="email"
          type="email"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          className="mt-1 w-full rounded-control border border-border bg-surface-subtle px-3 py-2 text-sm text-ink outline-none focus:border-accent"
          autoComplete="username"
        />
        <label className="mt-3 block text-xs font-medium text-ink" htmlFor="password">
          Password
        </label>
        <input
          id="password"
          type="password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          className="mt-1 w-full rounded-control border border-border bg-surface-subtle px-3 py-2 text-sm text-ink outline-none focus:border-accent"
          autoComplete="current-password"
          required
        />
        {error ? <p className="mt-2 text-xs text-rust-text">{error}</p> : null}
        <button
          type="submit"
          disabled={loading || !password}
          className="mt-4 w-full rounded-control bg-accent-fill px-3 py-2 text-sm font-semibold text-canvas disabled:opacity-50"
        >
          {loading ? "Memeriksa..." : "Masuk"}
        </button>
      </form>
    </main>
  );
}
