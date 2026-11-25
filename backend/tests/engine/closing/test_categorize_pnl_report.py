from __future__ import annotations

from app.ledger.categories import canonical
from app.closing.categorize import apply_rules, categorize_with_llm, needs_review
from app.ledger.matching import from_bank_line
from app.ledger.pnl import build_ledger, check_invariants, compute_pnl
from app.closing.report import build_facts, template_report, unsupported_numbers
from tests.engine.ingestion.conftest import FakeLlm

from .conftest import scripted_reply


def tx(i, direction, amount, description, account="BNI", notes=()):
    t = from_bank_line(
        {
            "id": str(i),
            "account": account,
            "posted_at": "2026-01-05T10:00:00",
            "direction": direction,
            "amount": amount,
            "description": description,
        }
    )
    t["notes"] += list(notes)
    return t


def test_canonical_aliases_and_ambiguous_labels():
    assert canonical("Beban Operasional-R&D") == "Biaya-R&D"
    assert (
        canonical("Biaya-Perlengkapan Kantor dan Aministrasi")
        == "Biaya-Perlengkapan Kantor dan Administrasi"
    )
    assert canonical("Persediaan") == "Bahan Baku"
    assert canonical("Transfer Antar Bank") is None


def test_rules_then_llm(px):
    interest = tx(1, "in", 661, "Interest on Account")
    tax = tx(2, "out", 35_662, "Tax")
    flour = tx(3, "out", 100_000, "Transfer BNI - PT FLIPTECH", notes=["Tepung beras"])
    unknown = tx(4, "out", 50_000, "Transfer BNI - X")
    pending = apply_rules([interest, tax, flour, unknown], learned={})
    assert [t["id"] for t in pending] == ["bank:3", "bank:4"]
    assert (interest["category"], tax["category"]) == ("Pendapatan Bunga", "Pajak")
    errors = categorize_with_llm(FakeLlm(reply=scripted_reply), px, pending)
    assert errors == []
    assert (flour["category"], flour["category_source"]) == ("Bahan Baku", "llm")
    assert needs_review(unknown) and not needs_review(flour)


def test_llm_batch_is_split_when_answer_is_broken(px):
    calls = []

    def reply(messages):
        calls.append(messages)
        return "not json" if len(calls) == 1 else scripted_reply(messages)

    items = [tx(i, "out", 1_000 + i, "x", notes=["tepung"]) for i in range(4)]
    errors = categorize_with_llm(FakeLlm(reply=reply), px, items)
    assert errors == [] and len(calls) == 3
    assert all(t["category"] == "Bahan Baku" for t in items)


def test_llm_category_against_direction_goes_to_review(px):
    t = tx(1, "out", 10, "x")
    categorize_with_llm(
        FakeLlm(
            reply=lambda m: (
                '{"items": [{"id": "bank:1", "category": '
                '"Pendapatan Usaha (Workshop)", "confidence": 0.99}]}'
            )
        ),
        px,
        [t],
    )
    assert t["confidence"] <= 0.3 and needs_review(t)


def test_pnl_and_invariants():
    items = [
        tx(1, "in", 1_000_000, "jual"),
        tx(2, "out", 300_000, "tepung"),
        tx(3, "out", 100_000, "gaji"),
        tx(4, "in", 500, "bunga"),
        tx(5, "out", 200_000, "pindah"),
        tx(6, "out", 2_500, "fee"),
    ]
    for t, category in zip(
        items,
        [
            "Pendapatan Usaha (Penjualan Produk)",
            "Bahan Baku",
            "Biaya-Gaji Karyawan",
            "Pendapatan Bunga",
            "Transfer Antar Rekening",
            "Biaya Admin Flip",
        ],
    ):
        t["category"], t["confidence"], t["category_source"] = category, 1.0, "rule"
    ledger = build_ledger(items)
    pnl = compute_pnl(ledger)
    assert (
        pnl["revenue"],
        pnl["cogs"],
        pnl["opex"],
        pnl["other_income"],
        pnl["other_expense"],
    ) == (1_000_000, 300_000, 100_000, 500, 2_500)
    assert pnl["net_profit"] == 598_000
    assert pnl["outside_pnl"] == {"transfer": -200_000}
    summary = {"account": "BNI", "opening_balance": 0, "closing_balance": 398_000}
    assert all(i["passed"] for i in check_invariants(ledger, pnl, [summary]))
    wrong = {**summary, "closing_balance": 1}
    assert not all(i["passed"] for i in check_invariants(ledger, pnl, [wrong]))


def test_number_gate():
    pnl = {
        "revenue": 15_250_000,
        "cogs": 0,
        "gross_profit": 15_250_000,
        "opex": 0,
        "operating_profit": 15_250_000,
        "other_income": 0,
        "other_expense": 0,
        "tax": 0,
        "net_profit": 15_250_000,
        "by_category": {},
    }
    facts = build_facts("2026-01", pnl, {"jumlah_transaksi": 9})
    assert (
        unsupported_numbers(
            "Laba bersih Januari 2026 Rp15.250.000 dari 9 transaksi.", facts
        )
        == []
    )
    assert unsupported_numbers("Laba bersih sekitar Rp15,25 juta.", facts) == []
    assert unsupported_numbers("Naik 6,2% menjadi Rp16.000.000.", facts) == [
        "6,2%",
        "Rp16.000.000",
    ]
    assert unsupported_numbers(template_report(facts), facts) == []
