from __future__ import annotations

import argparse
import sys
from collections import Counter
from contextlib import ExitStack
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from langgraph.checkpoint.sqlite import SqliteSaver

from app.engine_settings import phoenix_headers, settings
from app.ingestion.ocr import CachedOcrEngine
from app.ingestion.runner import (
    collect_inputs,
    new_run_id,
    resume_ingestion,
    run_ingestion,
)
from app.ingestion.store import IngestStore
from app.ledger.repository import ensure_schema
from app.observability.tracing import Phoenix
from app.llm.factory import build_embedder, build_llm, build_ocr

parser = argparse.ArgumentParser(
    description="Run the ingestion graph on files or folders."
)
parser.add_argument("paths", nargs="*")
parser.add_argument("--period", help="closing period, e.g. 2026-01")
parser.add_argument(
    "--resume",
    metavar="RUN_ID",
    help="continue a run that stopped, from its last checkpoint",
)
parser.add_argument(
    "--ocr", action="store_true", help="read scanned statements and receipt photos"
)
parser.add_argument(
    "--ocr-engine",
    choices=["vision", "rapid"],
    help="vision = LLM reads the image, rapid = local RapidOCR (default: OCR_ENGINE)",
)
parser.add_argument(
    "--db", default=None, help="store URL/path (default: engine settings)"
)
parser.add_argument("--no-db", action="store_true", help="do not persist results")
parser.add_argument(
    "--checkpoints", default=None, help="checkpoint path (default: engine settings)"
)
parser.add_argument(
    "--no-checkpoints", action="store_true", help="do not keep graph checkpoints"
)
parser.add_argument(
    "--no-llm", action="store_true", help="do not describe policy images with the LLM"
)
parser.add_argument(
    "--no-embed", action="store_true", help="store policy chunks without embeddings"
)
parser.add_argument(
    "--spans", default=None, help="SQLite span store for the trace page"
)
args = parser.parse_args()
s = settings()


def checkpointer_for(stack, db_path, checkpoints_path):
    if db_path and db_path.startswith(("postgresql://", "postgres://")):
        from langgraph.checkpoint.postgres import PostgresSaver

        saver = stack.enter_context(PostgresSaver.from_conn_string(db_path))
        saver.setup()
        return saver
    return stack.enter_context(SqliteSaver.from_conn_string(checkpoints_path))


if args.no_db:
    args.db = None
else:
    args.db = args.db or s.db_path
if args.no_checkpoints:
    args.checkpoints = None
else:
    args.checkpoints = args.checkpoints or s.checkpoints_path
args.spans = args.spans or s.spans_path
if args.resume and not args.checkpoints:
    parser.error("--resume needs checkpoints")
if not args.resume and (not args.paths or not args.period):
    parser.error("paths and --period are required unless --resume is given")

inputs = [] if args.resume else collect_inputs(args.paths)
run_id = args.resume or new_run_id(args.period)

with ExitStack() as stack:
    px = stack.enter_context(
        Phoenix(
            endpoint=s.phoenix_endpoint,
            headers=phoenix_headers(s),
            batch=s.phoenix_batch,
            spans_path=args.spans,
        )
    )
    store = stack.enter_context(IngestStore(args.db)) if args.db else None
    if store is not None:
        ensure_schema(store)
    checkpointer = (
        checkpointer_for(stack, args.db, args.checkpoints) if args.checkpoints else None
    )
    llm = build_llm(store, enabled=not args.no_llm)
    ocr = build_ocr(store, llm, px, args.ocr_engine) if args.ocr else None
    if ocr is not None:
        print(
            "ocr engine  :",
            getattr(ocr, "namespace", None) or getattr(ocr, "name", None) or "rapid",
        )
    embedder = build_embedder(enabled=not args.no_embed)

    try:
        if args.resume:
            out = resume_ingestion(
                run_id,
                px=px,
                ocr=ocr,
                store=store,
                checkpointer=checkpointer,
                llm=llm,
                embedder=embedder,
            )
        else:
            out = run_ingestion(
                inputs,
                args.period,
                px=px,
                ocr=ocr,
                store=store,
                llm=llm,
                embedder=embedder,
                checkpointer=checkpointer,
                run_id=run_id,
            )
    except Exception as error:
        print(f"run {run_id} stopped: {type(error).__name__}: {error}", file=sys.stderr)
        if checkpointer:
            print(f"continue with: --resume {run_id}", file=sys.stderr)
        raise SystemExit(1)

print("run_id    :", out["run_id"])
print("period    :", out["period"])
print("inputs    :", len(out.get("inputs", [])))
print("documents :", dict(Counter(d["doc_type"] for d in out.get("documents", []))))
print("issues    :", dict(Counter(i["code"] for i in out.get("issues", []))))
for i in out.get("issues", []):
    if i["code"] not in ("duplicate_file", "rejected"):
        print(f"  [{i['code']}] {i['message']}")

print("\nbank_lines  :", dict(Counter(l["account"] for l in out.get("bank_lines", []))))
for summary in out.get("statement_summaries", []):
    print(
        f"  summary {summary['account']}: {summary['period_start']}..{summary['period_end']}  "
        f"open {summary['opening_balance']:,}  out {summary['total_out']:,}  "
        f"in {summary['total_in']:,}  close {summary['closing_balance']:,}"
    )
print("book_entries:", dict(Counter(e["account"] for e in out.get("book_entries", []))))
print("evidences   :", dict(Counter(e["kind"] for e in out.get("evidences", []))))
print(
    "channels    :", dict(Counter(e.get("channel") for e in out.get("evidences", [])))
)
print(
    "policies    :",
    dict(Counter(p["title"][:40] for p in out.get("policy_chunks", []))),
)
for doc in out.get("policy_documents", []):
    print(
        f"  {doc['title'][:45]:45} images {doc['images_described']}/{doc['images_found']} described, "
        f"{len(doc['markdown']):,} chars markdown"
    )
print(
    "embedded    :",
    sum(1 for p in out.get("policy_chunks", []) if p.get("embedding")),
    "of",
    len(out.get("policy_chunks", [])),
    "chunks",
)
if isinstance(ocr, CachedOcrEngine):
    print(f"ocr cache   : {ocr.hits} hits, {ocr.misses} misses")
if store:
    label = (
        "postgres"
        if args.db and args.db.startswith(("postgresql://", "postgres://"))
        else args.db
    )
    print(f"stored in   : {label}")
