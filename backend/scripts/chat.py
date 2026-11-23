from __future__ import annotations

import argparse
import sys
from contextlib import ExitStack
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.chatbot.runner import ask
from app.engine_settings import phoenix_headers, settings
from app.ingestion.store import IngestStore
from app.ledger.repository import ensure_schema
from app.observability.tracing import Phoenix
from app.llm.factory import build_embedder, build_judge, build_llm

parser = argparse.ArgumentParser(
    description="Ask the bookkeeping chatbot (hitung / cari / catat)."
)
parser.add_argument(
    "message", nargs="*", help="message; omit for an interactive prompt"
)
parser.add_argument(
    "--period", help="e.g. 2026-01 (default: from the message or latest closing)"
)
parser.add_argument("--db", default=None)
parser.add_argument("--spans", default=None)
parser.add_argument("--no-llm", action="store_true")
parser.add_argument(
    "--no-jev", action="store_true", help="route intents with DeepSeek instead of Jev"
)
args = parser.parse_args()
s = settings()
args.db = args.db or s.db_path
args.spans = args.spans or s.spans_path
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
    llm = build_llm(store, enabled=not args.no_llm)
    judge = build_judge(store, enabled=not (args.no_llm or args.no_jev))
    embedder = build_embedder()

    def answer(message: str) -> None:
        out = ask(
            message,
            px=px,
            store=store,
            llm=llm,
            embedder=embedder,
            period=args.period,
            judge=judge,
        )
        print(
            f"[{out.get('intent')}{' / ' + out['query_id'] if out.get('query_id') else ''}]"
        )
        print(out.get("answer"))
        for issue in out.get("issues", []):
            print(f"  ! {issue['code']}: {issue['message'][:120]}")

    if args.message:
        answer(" ".join(args.message))
    else:
        while True:
            try:
                message = input("\n> ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if message:
                answer(message)
