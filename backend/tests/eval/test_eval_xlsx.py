"""Tests for synthetic evaluation .xlsx workbooks and parser integration."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.domain import RawInput
from app.eval.xlsx_fixtures import DATA_DIR, generate_eval_xlsx
from app.ingestion.nodes.intake import normalize
from app.ingestion.nodes.parse_cash_report import read_cash_report
from app.closing.state import Transaction
from app.ledger.pnl import build_ledger, check_invariants, compute_pnl


@pytest.fixture(scope="module")
def eval_xlsx_files():
    """Ensure eval xlsx files exist and return paths."""
    paths = generate_eval_xlsx(DATA_DIR)
    assert len(paths) == 3
    for p in paths:
        assert p.is_file(), f"File {p} must exist"
    return {
        "nusantara": DATA_DIR
        / "Cash Report Bank Nusantara-PT Contoh Komoditi 2026.xlsx",
        "swadaya": DATA_DIR / "Cash Report Bank Swadaya-PT Contoh Komoditi 2026.xlsx",
        "operasional": DATA_DIR
        / "Cash Report Operasional-PT Contoh Komoditi 2026.xlsx",
    }


def test_normalize_eval_xlsx(eval_xlsx_files):
    """Verify intake node detects doc_type and fictional bank accounts."""
    doc_nusantara = normalize(
        RawInput(source="upload", path=str(eval_xlsx_files["nusantara"]))
    )
    assert doc_nusantara["doc_type"] == "cash_report"
    assert doc_nusantara["account"] == "Bank Nusantara"

    doc_swadaya = normalize(
        RawInput(source="upload", path=str(eval_xlsx_files["swadaya"]))
    )
    assert doc_swadaya["doc_type"] == "cash_report"
    assert doc_swadaya["account"] == "Bank Swadaya"

    doc_ops = normalize(
        RawInput(source="upload", path=str(eval_xlsx_files["operasional"]))
    )
    assert doc_ops["doc_type"] == "cash_report"
    assert doc_ops["account"] == "Kas Operasional"


def test_read_cash_report_period_2026_01(eval_xlsx_files):
    """Verify read_cash_report extracts entries, opening balances, and ignores footers."""
    doc_nusantara = normalize(
        RawInput(source="upload", path=str(eval_xlsx_files["nusantara"]))
    )
    entries_nus, summary_nus, issues_nus = read_cash_report(doc_nusantara, "2026-01")
    assert not issues_nus, f"Unexpected issues in Nusantara: {issues_nus}"
    assert summary_nus is not None
    assert summary_nus["opening_balance"] == 50_000_000
    assert len(entries_nus) == 8

    # Check date forward-fill on the last entry (biaya administrasi)
    last_entry = entries_nus[-1]
    assert last_entry["description"] == "Biaya administrasi bulanan Bank Nusantara"
    assert last_entry["date"] == "2026-01-31"
    assert last_entry["direction"] == "out"
    assert last_entry["amount"] == 25_000

    # Swadaya: 3 entries in Jan 26 (tests 'Salinan dari ...' sheet picking)
    doc_swadaya = normalize(
        RawInput(source="upload", path=str(eval_xlsx_files["swadaya"]))
    )
    entries_swa, summary_swa, issues_swa = read_cash_report(doc_swadaya, "2026-01")
    assert not issues_swa
    assert summary_swa["opening_balance"] == 30_000_000
    assert len(entries_swa) == 3

    # Operasional: 3 entries in Jan 26
    doc_ops = normalize(
        RawInput(source="upload", path=str(eval_xlsx_files["operasional"]))
    )
    entries_ops, summary_ops, issues_ops = read_cash_report(doc_ops, "2026-01")
    assert not issues_ops
    assert summary_ops["opening_balance"] == 5_000_000
    assert len(entries_ops) == 3


def test_eval_xlsx_pnl_alignment(eval_xlsx_files):
    """Verify transactions from eval .xlsx compute exactly net profit Rp16.940.000."""
    doc_nus = normalize(
        RawInput(source="upload", path=str(eval_xlsx_files["nusantara"]))
    )
    doc_swa = normalize(RawInput(source="upload", path=str(eval_xlsx_files["swadaya"])))
    doc_ops = normalize(
        RawInput(source="upload", path=str(eval_xlsx_files["operasional"]))
    )

    entries_nus, _, _ = read_cash_report(doc_nus, "2026-01")
    entries_swa, _, _ = read_cash_report(doc_swa, "2026-01")
    entries_ops, _, _ = read_cash_report(doc_ops, "2026-01")

    all_entries = entries_nus + entries_swa + entries_ops
    transactions: list[Transaction] = []

    for idx, e in enumerate(all_entries, start=1):
        # Determine transaction kind
        kind = (
            "internal_transfer"
            if e["category"] == "Transfer Antar Rekening"
            else "cash_report"
        )
        transactions.append(
            Transaction(
                id=f"tx_eval_{idx}",
                account=e["account"],
                date=e["date"] or "2026-01-01",
                direction=e["direction"],
                amount=e["amount"],
                description=e["description"],
                notes=[],
                bank_line_id=None,
                book_entry_ids=[e["id"]],
                evidence_ids=[],
                kind=kind,
                category=e["category"] or "Lain-lain",
                confidence=1.0,
                category_source="rule",
                reason="eval test",
            )
        )

    ledger = build_ledger(transactions)
    pnl = compute_pnl(ledger)
    invariants = check_invariants(ledger, pnl, [])

    assert all(inv["passed"] for inv in invariants)
    assert pnl["revenue"] == 43_000_000
    assert pnl["cogs"] == 16_700_000
    assert pnl["gross_profit"] == 26_300_000
    assert pnl["opex"] == 8_870_000
    assert pnl["operating_profit"] == 17_430_000
    assert pnl["other_income"] == 35_000
    assert pnl["other_expense"] == 25_000
    assert pnl["tax"] == 500_000
    assert pnl["net_profit"] == 16_940_000

    # Capex and transfer excluded from PnL
    assert pnl["outside_pnl"].get("capex") == -7_500_000
    assert pnl["outside_pnl"].get("transfer") == 0
