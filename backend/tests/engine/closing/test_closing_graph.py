from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from langgraph.checkpoint.memory import InMemorySaver

from app.ledger.repository import latest_closing, review_items_for_run, rows
from app.closing.runner import answer_review, pending_review, run_closing


def test_closing_pauses_for_review_then_finishes(px, ingested, scripted_llm, tmp_path):
    checkpointer = InMemorySaver()
    packets = str(tmp_path / "packets")
    paused = run_closing(
        "2026-01",
        px=px,
        store=ingested,
        llm=scripted_llm,
        checkpointer=checkpointer,
        run_id="close-1",
        packet_dir=packets,
    )
    items = pending_review(paused)
    assert [i["description"] for i in items] == ["Transfer BNI - PT VENDOR TIGA"]
    stored = review_items_for_run(ingested, "close-1")
    assert [i["status"] for i in stored] == ["pending"]
    assert stored[0]["suggestion"] == items[0]["suggestion"]
    assert latest_closing(ingested, "2026-01") is None

    done = answer_review(
        "close-1",
        {items[0]["id"]: "Biaya-Operasional"},
        px=px,
        store=ingested,
        checkpointer=checkpointer,
        llm=scripted_llm,
        packet_dir=packets,
    )
    answered = review_items_for_run(ingested, "close-1")
    assert answered[0]["status"] == "answered"
    assert answered[0]["answered_category"] == "Biaya-Operasional"
    sources = Counter(t["category_source"] for t in done["transactions"])
    assert sources["pic"] == 1 and sources["llm"] == 2
    assert all(i["passed"] for i in done["invariants"])
    assert done["verdict"]["passed"] and not done["verdict"]["used_template"]
    assert done["report"].startswith("Laba bersih Januari 2026")

    pnl = done["pnl"]
    assert pnl["revenue"] == 250_000
    assert (
        pnl["net_profit"]
        == pnl["revenue"]
        + pnl["other_income"]
        - pnl["cogs"]
        - pnl["opex"]
        - pnl["other_expense"]
        - pnl["tax"]
    )
    closing = latest_closing(ingested, "2026-01")
    assert (
        closing["run_id"] == "close-1"
        and json.loads(closing["pnl"])["net_profit"] == pnl["net_profit"]
    )
    assert len(
        rows(ingested, "SELECT * FROM ledger_entries WHERE run_id = ?", ("close-1",))
    ) == len(done["ledger"])
    assert rows(ingested, "SELECT category FROM category_rules") == []

    folder = Path(done["packet_path"])
    packet = json.loads((folder / "packet.json").read_text(encoding="utf-8"))
    assert packet["sha256"] and packet["pnl"]["net_profit"] == pnl["net_profit"]
    assert (folder / "laporan_2026-01.xlsx").exists()


def test_answer_without_notes_is_not_learned(px, ingested, scripted_llm, tmp_path):
    checkpointer = InMemorySaver()
    paused = run_closing(
        "2026-01",
        px=px,
        store=ingested,
        llm=scripted_llm,
        checkpointer=checkpointer,
        run_id="b",
        packet_dir=str(tmp_path),
    )
    answer_review(
        "b",
        {pending_review(paused)[0]["id"]: "Biaya-Operasional"},
        px=px,
        store=ingested,
        checkpointer=checkpointer,
        llm=scripted_llm,
        packet_dir=str(tmp_path),
    )
    again = run_closing(
        "2026-01",
        px=px,
        store=ingested,
        llm=scripted_llm,
        checkpointer=InMemorySaver(),
        run_id="c",
        packet_dir=str(tmp_path),
    )
    assert len(pending_review(again)) == 1


def test_learned_rule_from_notes_is_applied():
    from app.closing.categorize import apply_rules, learned_key
    from app.ledger.matching import from_bank_line

    def make(i, note):
        t = from_bank_line(
            {
                "id": str(i),
                "account": "BNI",
                "posted_at": "2026-01-05T10:00:00",
                "direction": "out",
                "amount": 1_000,
                "description": "Transfer BNI - PT FLIPTECH LENTERA",
            }
        )
        t["notes"].append(note)
        return t

    reviewed, same, other = (
        make(1, "Iuran Jumat Berkah"),
        make(2, "Iuran Jumat Berkah"),
        make(3, "Mocaf 50 kg"),
    )
    rules = {learned_key(reviewed): "Biaya-Sosial"}
    pending = apply_rules([same, other], rules)
    assert same["category"] == "Biaya-Sosial" and pending == [other]
    assert learned_key(make(4, "")) is None


def test_auto_accept_and_no_llm(px, ingested, tmp_path):
    out = run_closing(
        "2026-01",
        px=px,
        store=ingested,
        llm=None,
        checkpointer=InMemorySaver(),
        run_id="x",
        packet_dir=str(tmp_path),
        auto_accept_review=True,
    )
    codes = {i["code"] for i in out["issues"]}
    assert {"llm_off", "review_auto_accepted"} <= codes
    assert out["verdict"]["used_template"] and out["verdict"]["passed"]
    assert Path(out["packet_path"], "packet.json").exists()


def test_empty_period(px, ingested, tmp_path):
    out = run_closing(
        "2030-01",
        px=px,
        store=ingested,
        checkpointer=InMemorySaver(),
        run_id="e",
        packet_dir=str(tmp_path),
        auto_accept_review=True,
    )
    assert "period_empty" in {i["code"] for i in out["issues"]}


def test_failed_invariants_block_workbook_and_active_queries(
    px, ingested, scripted_llm, tmp_path
):
    from app.api.v1.ctb.services import closings_list, monthly_series
    from app.chatbot.queries import closing_for, run_query
    from app.closing.runner import pending_review

    # Corrupt statement summary closing balance so saldo invariant fails
    with ingested.lock, ingested.connection:
        ingested.connection.execute(
            "UPDATE statement_summaries SET closing_balance = closing_balance + 999999"
        )

    packets = tmp_path / "packets_fail"
    paused = run_closing(
        "2026-01",
        px=px,
        store=ingested,
        llm=scripted_llm,
        checkpointer=InMemorySaver(),
        run_id="close-fail-1",
        packet_dir=str(packets),
        auto_accept_review=True,
    )
    assert not pending_review(paused)
    assert not all(i["passed"] for i in paused["invariants"])
    assert (packets / "close-fail-1" / "packet.json").exists()
    assert not (packets / "close-fail-1" / "laporan_2026-01.xlsx").exists()

    # Audit history retains failed run, but active dashboard/chatbot/chart queries block it
    history = closings_list(ingested)
    assert any(
        r["run_id"] == "close-fail-1" and r["status"] == "failed" for r in history
    )
    assert latest_closing(ingested, "2026-01") is None
    assert closing_for(ingested, "2026-01") is None
    assert monthly_series(ingested) == []
    assert "error" in run_query(ingested, "laba_rugi", {}, "2026-01")
