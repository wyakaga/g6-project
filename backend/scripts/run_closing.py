from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from contextlib import ExitStack
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from langgraph.checkpoint.sqlite import SqliteSaver

from app.closing.report import rupiah
from app.closing.runner import (
    answer_review,
    new_closing_id,
    pending_review,
    run_closing,
)
from app.engine_settings import phoenix_headers, settings
from app.ingestion.store import IngestStore
from app.ledger.repository import ensure_schema
from app.observability.tracing import Phoenix
from app.llm.factory import build_judge, build_llm

parser = argparse.ArgumentParser(
    description="Close the books for a period (run ingestion first)."
)
parser.add_argument("--period", help="e.g. 2026-01")
parser.add_argument(
    "--answers",
    metavar="FILE",
    help="JSON {transaction_id: category} to resume a paused closing",
)
parser.add_argument(
    "--run", metavar="RUN_ID", help="closing run to resume with --answers"
)
parser.add_argument(
    "--auto-accept",
    action="store_true",
    help="accept low-confidence categories without review",
)
parser.add_argument("--db", default=None)
parser.add_argument("--checkpoints", default=None)
parser.add_argument("--packets", default=None)
parser.add_argument("--spans", default=None)
parser.add_argument("--no-llm", action="store_true")
parser.add_argument(
    "--no-jev", action="store_true", help="categorize with DeepSeek instead of Jev"
)
args = parser.parse_args()
if args.answers and not args.run:
    parser.error("--answers needs --run")
if not args.answers and not args.period:
    parser.error("--period is required")
s = settings()
args.db = args.db or s.db_path
args.checkpoints = args.checkpoints or s.checkpoints_path
args.packets = args.packets or s.packets_dir
args.spans = args.spans or s.spans_path


def checkpointer_for(stack, db_path, checkpoints_path):
    if db_path and db_path.startswith(("postgresql://", "postgres://")):
        from langgraph.checkpoint.postgres import PostgresSaver

        saver = stack.enter_context(PostgresSaver.from_conn_string(db_path))
        saver.setup()
        return saver
    return stack.enter_context(SqliteSaver.from_conn_string(checkpoints_path))


with ExitStack() as stack:
    px = stack.enter_context(
        Phoenix(
            endpoint=s.phoenix_endpoint,
            headers=phoenix_headers(s),
            batch=s.phoenix_batch,
            spans_path=args.spans,
        )
    )
    store = stack.enter_context(IngestStore(args.db))
    ensure_schema(store)
    checkpointer = checkpointer_for(stack, args.db, args.checkpoints)
    llm = build_llm(store, enabled=not args.no_llm)
    judge = build_judge(store, enabled=not (args.no_llm or args.no_jev))
    if args.answers:
        answers = json.loads(Path(args.answers).read_text(encoding="utf-8"))
        out = answer_review(
            args.run,
            answers,
            px=px,
            store=store,
            checkpointer=checkpointer,
            llm=llm,
            packet_dir=args.packets,
            judge=judge,
        )
    else:
        run_id = new_closing_id(args.period)
        out = run_closing(
            args.period,
            px=px,
            store=store,
            llm=llm,
            checkpointer=checkpointer,
            run_id=run_id,
            packet_dir=args.packets,
            auto_accept_review=args.auto_accept,
            judge=judge,
        )

pending = pending_review(out)
print("run_id      :", out["run_id"])
print(
    "transactions:",
    len(out.get("transactions", [])),
    dict(Counter(t["category_source"] for t in out.get("transactions", []))),
)
print("issues      :", dict(Counter(i["code"] for i in out.get("issues", []))))
if pending:
    path = Path(args.packets) / f"{out['run_id']}_review.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {i["id"]: i["suggestion"] for i in pending}, ensure_ascii=False, indent=1
        ),
        encoding="utf-8",
    )
    print(f"\nPAUSED for PIC review: {len(pending)} transactions")
    for item in pending[:15]:
        print(
            f"  {item['id'][:34]:34} {item['date']} {item['direction']:3} {item['amount']:>12,}  "
            f"{item['suggestion']} ({item['confidence']})  {item['description'][:35]}"
        )
    print(f"\nedit {path} then run: --run {out['run_id']} --answers {path}")
    sys.exit(2)

pnl = out.get("pnl", {})
for label, key in [
    ("Pendapatan", "revenue"),
    ("HPP", "cogs"),
    ("Beban operasional", "opex"),
    ("Pendapatan lain", "other_income"),
    ("Beban lain", "other_expense"),
    ("Pajak", "tax"),
    ("Laba bersih", "net_profit"),
]:
    print(f"{label:18}: {rupiah(pnl.get(key, 0))}")
print(
    "invariants  :",
    ["ok" if i["passed"] else f"FAIL {i['name']}" for i in out.get("invariants", [])],
)
if out.get("verdict"):
    print("verifier    :", out["verdict"])
print("\n" + (out.get("report") or "(no report: invariants failed)"))
print("\npacket      :", out.get("packet_path"))
