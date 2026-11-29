"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { api } from "@/lib/api";
import type { ReviewSummary } from "@/lib/types";

const NAV = [
  { href: "/dashboard", label: "Dashboard" },
  { href: "/upload", label: "Upload" },
  { href: "/documents", label: "Documents" },
  { href: "/graph", label: "Graph" },
  { href: "/closings", label: "Closing" },
  { href: "/review", label: "Review" },
  { href: "/ledger", label: "Ledger" },
  { href: "/chat", label: "Chat" },
  { href: "/trace", label: "Trace" },
  { href: "/observability", label: "Observability" },
  { href: "/settings", label: "Settings" },
];

export function TopBar() {
  const pathname = usePathname();
  const [review, setReview] = useState<ReviewSummary | null>(null);

  const load = useCallback(() => {
    api<ReviewSummary>("/api/v1/review/summary")
      .then(setReview)
      .catch(() => setReview(null));
  }, []);

  useEffect(() => {
    load();
    const handler = () => load();
    window.addEventListener("review-changed", handler);
    return () => window.removeEventListener("review-changed", handler);
  }, [load, pathname]);

  const pending = review?.total ?? 0;

  return (
    <header className="flex h-16 flex-shrink-0 items-center justify-between gap-6 border-b border-border bg-surface px-6">
      <Link href="/dashboard" className="flex flex-col">
        <span className="font-display text-[18px] font-semibold leading-tight tracking-tight text-ink">
          Lokality
        </span>
        <span className="mt-0.5 text-[11px] leading-tight text-text-secondary">
          PT Lokal Komoditi Indonesia
        </span>
      </Link>

      <nav
        className="flex items-center gap-4 overflow-x-auto text-[12px] xl:gap-6"
        aria-label="Navigasi utama"
      >
        {NAV.map((item) => (
          <NavLink
            key={item.href}
            href={item.href}
            badge={item.href === "/review" && pending > 0 ? pending : null}
          >
            {item.label}
          </NavLink>
        ))}
      </nav>
    </header>
  );
}

function NavLink({
  href,
  badge,
  children,
}: {
  href: string;
  badge?: number | null;
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const isActive = pathname === href || pathname.startsWith(`${href}/`);

  return (
    <Link
      href={href}
      className="group relative flex flex-col items-center py-2 focus-visible:rounded-control"
    >
      <span className="flex items-center gap-1.5">
        <span
          className={`whitespace-nowrap transition-colors ${
            isActive
              ? "font-semibold text-ink"
              : "font-normal text-text-secondary group-hover:text-ink"
          }`}
        >
          {children}
        </span>
        {badge ? (
          <span
            className="inline-flex min-w-[16px] items-center justify-center rounded-full bg-rust-fill px-1 text-[10px] font-semibold leading-4 text-canvas"
            aria-label={`${badge} item perlu ditinjau`}
          >
            {badge > 99 ? "99+" : badge}
          </span>
        ) : null}
      </span>
      {isActive ? (
        <span
          className="absolute bottom-0 h-0.5 w-full rounded-full bg-accent-text"
          aria-hidden="true"
        />
      ) : null}
    </Link>
  );
}
