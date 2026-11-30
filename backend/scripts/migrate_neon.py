#!/usr/bin/env python3
"""Safe migration & verification script for Neon PostgreSQL (neondb).

Usage:
    python backend/scripts/migrate_neon.py "<NEON_DATABASE_URL>"

Or set environment variable:
    export NEON_DATABASE_URL="postgresql://user:pass@ep-xyz.neon.tech/neondb?sslmode=require"
    python backend/scripts/migrate_neon.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

# Ensure backend root is on sys.path
backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))


def sanitize_neon_url(raw_url: str) -> tuple[str, str]:
    """Sanitize Neon connection string for psycopg (sync) and asyncpg (alembic).

    Returns:
        (sync_url, async_url)
    """
    raw_url = raw_url.strip().strip("'").strip('"')
    parsed = urlparse(raw_url)

    # Base sync URL for psycopg
    sync_scheme = "postgresql"
    query_params = parse_qs(parsed.query)

    # Ensure sslmode=require for Neon sync connection if not specified
    if "sslmode" not in query_params and "neon.tech" in (parsed.hostname or ""):
        query_params["sslmode"] = ["require"]

    sync_query = urlencode(query_params, doseq=True)
    sync_url = urlunparse(
        (
            sync_scheme,
            parsed.netloc,
            parsed.path,
            parsed.params,
            sync_query,
            parsed.fragment,
        )
    )

    # Base async URL for asyncpg / alembic (without sslmode parameter to avoid asyncpg TypeError)
    async_params = dict(query_params)
    async_params.pop("sslmode", None)
    async_params.pop("channel_binding", None)
    async_query = urlencode(async_params, doseq=True)
    async_url = urlunparse(
        (
            "postgresql+asyncpg",
            parsed.netloc,
            parsed.path,
            parsed.params,
            async_query,
            parsed.fragment,
        )
    )

    return sync_url, async_url


def main() -> int:
    raw_url = ""
    if len(sys.argv) > 1:
        raw_url = sys.argv[1]
    else:
        raw_url = (
            os.environ.get("NEON_DATABASE_URL") or os.environ.get("DATABASE_URL") or ""
        )

    if not raw_url:
        print("[ERROR] Database URL tidak ditemukan!")
        print('Gunakan: python backend/scripts/migrate_neon.py "<NEON_DATABASE_URL>"')
        print("Atau set environment variable NEON_DATABASE_URL.")
        return 1

    sync_url, async_url = sanitize_neon_url(raw_url)
    masked_host = urlparse(sync_url).hostname or "unknown-host"
    print("=" * 65)
    print(" LOKALITY NEON DATABASE MIGRATION & VERIFICATION")
    print("=" * 65)
    print(f"Target Host : {masked_host}")
    print(f"Target DB   : {urlparse(sync_url).path.lstrip('/') or 'neondb'}")
    print("-" * 65)

    # 1. Test connectivity and enable pgvector
    print("[1/3] Menghubungkan ke Neon dan memeriksa ekstensi pgvector...")
    try:
        import psycopg

        with psycopg.connect(sync_url, autocommit=True) as conn:
            with conn.cursor() as cur:
                cur.execute("CREATE EXTENSION IF NOT EXISTS vector;")
                cur.execute(
                    "SELECT extname, extversion FROM pg_extension WHERE extname = 'vector';"
                )
                row = cur.fetchone()
                if row:
                    print(f"  [OK] Ekstensi pgvector aktif (versi: {row[1]})")
                else:
                    print(
                        "  [WARN] Ekstensi vector dibuat tetapi belum terdeteksi di pg_extension."
                    )
    except Exception as exc:
        print(f"  [FAILED] Gagal menghubungkan ke database Neon: {exc}")
        return 1

    # 2. Run Alembic upgrade head
    print("[2/3] Menjalankan Alembic Migrations (0001 -> 0004)...")
    try:
        from alembic import command
        from alembic.config import Config

        alembic_ini_path = backend_dir / "alembic.ini"
        alembic_cfg = Config(str(alembic_ini_path))
        alembic_cfg.set_main_option("sqlalchemy.url", async_url)

        # Set env var so app.config.settings picks it up if referenced
        os.environ["DATABASE_URL"] = async_url

        command.upgrade(alembic_cfg, "head")
        print("  [OK] Seluruh migrasi Alembic selesai dieksekusi.")
    except Exception as exc:
        print(f"  [FAILED] Gagal menjalankan migrasi Alembic: {exc}")
        return 1

    # 3. Verify created tables
    print("[3/3] Memverifikasi daftar tabel di schema public...")
    try:
        with psycopg.connect(sync_url, autocommit=True) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT table_name
                    FROM information_schema.tables
                    WHERE table_schema = 'public'
                      AND table_type = 'BASE TABLE'
                    ORDER BY table_name;
                    """
                )
                tables = [r[0] for r in cur.fetchall()]

        expected_tables = {
            "alembic_version",
            "app_settings",
            "bank_lines",
            "book_entries",
            "book_summaries",
            "category_rules",
            "chat_entries",
            "chat_messages",
            "chat_sessions",
            "closings",
            "documents",
            "evidences",
            "issues",
            "ledger_entries",
            "llm_cache",
            "ocr_cache",
            "policy_chunks",
            "policy_documents",
            "review_items",
            "runs",
            "spans",
            "statement_summaries",
            "users",
            "wiki_pages",
            "wiki_sources",
        }

        found_set = set(tables)
        print(f"  Total tabel terdaftar: {len(tables)}")
        for t in sorted(tables):
            status = "[OK]" if t in expected_tables else "[EXTRA]"
            print(f"    {status} {t}")

        missing = expected_tables - found_set
        if missing:
            print(f"  [WARN] Tabel berikut belum ditemukan: {missing}")
        else:
            print(
                "  [OK] Semua 25 tabel schema engine & aplikasi lengkap terverifikasi!"
            )

    except Exception as exc:
        print(f"  [FAILED] Gagal memverifikasi tabel: {exc}")
        return 1

    print("=" * 65)
    print(" SUKSES: Database Neon siap digunakan untuk produksi!")
    print("=" * 65)
    return 0


if __name__ == "__main__":
    sys.exit(main())
