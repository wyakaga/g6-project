"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

export function TopBar() {
  return (
    <header className="h-16 border-b border-border bg-surface px-8 flex items-center justify-between flex-shrink-0">
      <div className="flex flex-col">
        <span className="font-display text-[18px] font-semibold tracking-tight text-ink leading-tight">
          Lokality
        </span>
        <span className="text-[11px] text-text-secondary font-sans leading-tight mt-0.5">
          PT Lokal Komoditi Indonesia
        </span>
      </div>

      <nav className="flex items-center gap-6 text-[13px]" aria-label="Navigasi utama">
        <NavLink href="/dasbor">Dasbor</NavLink>
        <NavLink href="/tanya-data">Tanya Data</NavLink>
      </nav>
    </header>
  );
}

function NavLink({ href, children }: { href: string; children: React.ReactNode }) {
  const pathname = usePathname();
  const isActive = pathname === href || pathname.startsWith(href + "/");

  return (
    <Link
      href={href}
      className="relative flex flex-col items-center py-2 group focus-visible:rounded-control"
    >
      <span
        className={`transition-colors ${
          isActive
            ? "text-ink font-semibold"
            : "text-text-secondary group-hover:text-ink font-normal"
        }`}
      >
        {children}
      </span>
      {isActive && (
        <span
          className="absolute bottom-0 h-0.5 w-full bg-accent-text rounded-full"
          aria-hidden="true"
        />
      )}
    </Link>
  );
}
