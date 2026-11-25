#!/usr/bin/env python3
"""CLI tool for compiling, linting, exporting, and inspecting the Lokality SOP wiki."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Add backend directory to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.engine_settings import settings as load_settings
from app.ingestion.store import IngestStore
from app.ledger.repository import ensure_schema, rows
from app.llm.factory import build_llm
from app.observability.tracing import Phoenix
from app.wiki import (
    WikiPage,
    WikiSourceRecord,
    compile_wiki_incremental,
    lint_wiki,
    sync_wiki_to_dir,
)


def _get_store(db_path: str | None) -> IngestStore:
    s = load_settings()
    path = db_path or s.db_path
    store = IngestStore(path)
    ensure_schema(store)
    return store


def cmd_compile(args: argparse.Namespace) -> None:
    store = _get_store(args.db)
    s = load_settings()
    wiki_dir = args.wiki_dir or s.wiki_dir or "data/wiki"

    doc_rows = rows(
        store,
        """SELECT d.id as doc_id, d.path, d.hash as file_hash, p.title, p.markdown
           FROM documents d
           LEFT JOIN policy_documents p ON d.id = p.doc_id
           WHERE d.doc_type = 'policy'""",
    )
    docs = [
        {
            "doc_id": r["doc_id"],
            "title": r["title"] or r["doc_id"],
            "markdown": r["markdown"] or "",
            "file_hash": r["file_hash"] or "",
            "page_count": 1,
        }
        for r in doc_rows
        if r["markdown"]
    ]

    print(f"Memuat {len(docs)} dokumen kebijakan dari database...")

    existing_pages = [WikiPage.from_dict(p) for p in store.load_wiki_pages()]
    existing_sources = [
        WikiSourceRecord.from_dict(src) for src in store.load_wiki_sources()
    ]

    llm = None if args.no_llm else build_llm(store)
    px = Phoenix(endpoint=None, batch=False)

    result = compile_wiki_incremental(
        documents=docs,
        existing_pages=existing_pages,
        existing_sources=existing_sources,
        llm=llm,
        px=px,
        force=args.force,
        wiki_dir=wiki_dir if not args.no_export else None,
    )

    store.save_wiki_state(
        pages=[p.to_dict() for p in result.pages],
        sources=[s.to_dict() for s in result.sources],
    )

    print(f"Kompilasi selesai:")
    print(f"  - Halaman baru      : {result.pages_created}")
    print(f"  - Halaman diupdate  : {result.pages_updated}")
    print(f"  - Halaman tidak ubah: {result.pages_unchanged}")
    print(f"  - Total halaman wiki: {len(result.pages)}")
    if not args.no_export:
        print(f"  - Sinkronisasi disk : {wiki_dir}")


def cmd_lint(args: argparse.Namespace) -> None:
    store = _get_store(args.db)
    raw_pages = store.load_wiki_pages()
    pages = [WikiPage.from_dict(p) for p in raw_pages]
    print(f"Melakukan lint pada {len(pages)} halaman wiki...")

    llm = None if args.no_llm else build_llm(store)
    report = lint_wiki(pages, llm=llm)

    print(f"\nHasil Lint ({report.summary}):")
    if not report.findings:
        print("  ✓ Tidak ada masalah ditemukan.")
        return

    for f in report.findings:
        icon = "✗ [ERROR]" if f.severity == "error" else "⚠ [WARN]"
        print(f"  {icon} [{f.code}] {f.slug}: {f.message}")

    if not report.ok:
        sys.exit(1)


def cmd_export(args: argparse.Namespace) -> None:
    store = _get_store(args.db)
    raw_pages = store.load_wiki_pages()
    pages = [WikiPage.from_dict(p) for p in raw_pages]
    out_dir = args.out_dir or "data/wiki"
    print(f"Mengekspor {len(pages)} halaman wiki ke '{out_dir}'...")
    sync_wiki_to_dir(pages, out_dir)
    print("Ekspor selesai.")


def cmd_inspect(args: argparse.Namespace) -> None:
    store = _get_store(args.db)
    page_data = store.load_wiki_page(args.slug)
    if not page_data:
        print(f"Halaman dengan slug '{args.slug}' tidak ditemukan.", file=sys.stderr)
        sys.exit(1)

    print(f"Slug          : {page_data['slug']}")
    print(f"Judul         : {page_data['title']}")
    print(f"Jenis         : {page_data['kind']}")
    print(f"Versi         : {page_data['version']}")
    print(f"Pranala keluar: {', '.join(page_data.get('outgoing_links') or []) or '-'}")
    print(f"Dokumen sumber: {', '.join(page_data.get('source_doc_ids') or []) or '-'}")
    print(f"Diperbarui    : {page_data['updated_at']}")
    print("-" * 60)
    print(page_data["body_markdown"])


def main() -> None:
    parser = argparse.ArgumentParser(description="Kelola Wiki SOP Lokality")
    parser.add_argument("--db", help="Path database SQLite / URL PostgreSQL")
    subparsers = parser.add_subparsers(dest="command", required=True)

    # compile
    compile_p = subparsers.add_parser(
        "compile", help="Kompilasi dokumen kebijakan ke wiki"
    )
    compile_p.add_argument("--force", action="store_true", help="Paksa kompilasi ulang")
    compile_p.add_argument("--wiki-dir", help="Direktori target ekspor markdown")
    compile_p.add_argument(
        "--no-export", action="store_true", help="Jangan sinkron ke disk"
    )
    compile_p.add_argument("--no-llm", action="store_true", help="Nonaktifkan LLM")
    compile_p.set_defaults(func=cmd_compile)

    # lint
    lint_p = subparsers.add_parser("lint", help="Jalankan pemeriksaan lint wiki")
    lint_p.add_argument(
        "--no-llm", action="store_true", help="Nonaktifkan LLM contradiction check"
    )
    lint_p.set_defaults(func=cmd_lint)

    # export
    export_p = subparsers.add_parser(
        "export", help="Ekspor halaman wiki ke direktori markdown"
    )
    export_p.add_argument("--out-dir", default="data/wiki", help="Direktori output")
    export_p.set_defaults(func=cmd_export)

    # inspect
    inspect_p = subparsers.add_parser("inspect", help="Tampilkan detail halaman wiki")
    inspect_p.add_argument("slug", help="Slug halaman wiki yang ingin diperiksa")
    inspect_p.set_defaults(func=cmd_inspect)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
