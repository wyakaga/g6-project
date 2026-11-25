from __future__ import annotations

from app.ingestion.nodes.intake import normalize
from app.ingestion.nodes.parse_mutation import (
    check_against_summary,
    parse_bri_summary,
    parse_bri_text,
    parse_mutation,
)

from .conftest import (
    BRI_ROWS,
    FakeOcrEngine,
    bri_statement_lines,
    runtime_for,
    write_scanned_pdf,
    write_text_pdf,
)


def bri_text() -> str:
    return "\n".join(bri_statement_lines(5_000_000, BRI_ROWS))


def test_parse_bri_text_reads_every_row():
    rows = list(parse_bri_text(bri_text()))
    assert len(rows) == 3
    posted, description, debit, credit, balance = rows[0]
    assert posted.isoformat() == "2026-01-07T11:15:39"
    assert description == "MPN 0001 IBIZ"
    assert (debit, credit, balance) == (500_000, 0, 4_500_000)
    assert rows[2][3] == 10_000


def test_parse_bri_summary():
    summary = parse_bri_summary(bri_text())
    assert summary == {
        "period_start": "2026-01-01",
        "period_end": "2026-01-31",
        "opening_balance": 5_000_000,
        "total_out": 1_750_000,
        "total_in": 10_000,
        "closing_balance": 3_260_000,
    }


def test_check_against_summary_detects_missing_line():
    summary = {
        "doc_id": "d",
        "account": "BRI",
        "period_start": None,
        "period_end": None,
        "opening_balance": 1_000,
        "total_out": 300,
        "total_in": 50,
        "closing_balance": 750,
    }
    lines = [{"direction": "out", "amount": 300}, {"direction": "in", "amount": 50}]
    assert check_against_summary(lines, summary) == []
    codes = {i["code"] for i in check_against_summary(lines[:1], summary)}
    assert codes == {"statement_totals_mismatch"}


def test_node_text_pdf(px, tmp_path):
    pdf = write_text_pdf(
        tmp_path / "Mutasi Rekening BRI-Januari 2026.pdf",
        bri_statement_lines(5_000_000, BRI_ROWS),
    )
    state = {
        "period": "2026-01",
        "documents": [normalize({"source": "upload", "path": str(pdf)})],
    }
    out = parse_mutation(state, runtime_for(px))
    assert len(out["bank_lines"]) == 3
    assert out["statement_summaries"][0]["closing_balance"] == 3_260_000
    assert out["issues"] == []


def test_node_scanned_pdf_without_ocr(px, tmp_path):
    pdf = write_scanned_pdf(tmp_path / "BNI_Mutasi_Januari_2026.pdf")
    state = {
        "period": "2026-01",
        "documents": [normalize({"source": "upload", "path": str(pdf)})],
    }
    out = parse_mutation(state, runtime_for(px))
    assert out["bank_lines"] == []
    assert [i["code"] for i in out["issues"]] == ["scanned_pdf"]


def test_node_scanned_pdf_with_ocr(px, tmp_path):
    pdf = write_scanned_pdf(tmp_path / "BNI_Mutasi_Januari_2026.pdf")
    state = {
        "period": "2026-01",
        "documents": [normalize({"source": "upload", "path": str(pdf)})],
    }
    out = parse_mutation(state, runtime_for(px, ocr=FakeOcrEngine()))
    assert [l["direction"] for l in out["bank_lines"]] == ["out", "in", "out"]
    assert out["statement_summaries"][0]["account"] == "BNI"
    assert out["issues"] == []
