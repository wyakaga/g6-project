"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const NAV = [
  { href: "/dashboard", label: "Dashboard" },
  { href: "/upload", label: "Upload" },
  { href: "/documents", label: "Documents" },
  { href: "/closings", label: "Closing" },
  { href: "/review", label: "Review" },
  { href: "/ledger", label: "Ledger" },
  { href: "/chat", label: "Chat" },
  { href: "/trace", label: "Trace" },
  { href: "/settings", label: "Settings" },
];

export function TopBar() {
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
          <NavLink key={item.href} href={item.href}>
            {item.label}
          </NavLink>
        ))}
      </nav>
    </header>
  );
}

function NavLink({ href, children }: { href: string; children: React.ReactNode }) {
  const pathname = usePathname();
  const isActive = pathname === href || pathname.startsWith(`${href}/`);

  return (
    <Link
      href={href}
      className="group relative flex flex-col items-center py-2 focus-visible:rounded-control"
    >
      <span
        className={`whitespace-nowrap transition-colors ${
          isActive
            ? "font-semibold text-ink"
            : "font-normal text-text-secondary group-hover:text-ink"
        }`}
      >
        {children}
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
