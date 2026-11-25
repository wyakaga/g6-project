from __future__ import annotations

import pytest

from app.ingestion.nodes.intake import (
    guess_account,
    guess_doc_type,
    intake_node,
    normalize,
)
from app.ingestion.runner import collect_inputs

from .conftest import runtime_for


@pytest.mark.parametrize(
    ("name", "mime", "expected"),
    [
        ("photo_1.jpg", "image/jpeg", "bukti"),
        ("Mutasi Rekening BRI-Januari 2026.pdf", "application/pdf", "mutasi"),
        ("BNI_Mutasi_Januari_2026.pdf", "application/pdf", "mutasi"),
        (
            "Cash Report BNI.xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "cash_report",
        ),
        ("Draft SOP Pencatatan Uang Keluar.pdf", "application/pdf", "policy"),
        ("Draft Diagram Alir Pencatatan Keuangan.pdf", "application/pdf", "policy"),
        (
            "Q&A PT Contoh.docx",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "policy",
        ),
        ("Laporan Sopir.pdf", "application/pdf", None),
        (
            "(Contoh) Business Finance.xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            None,
        ),
    ],
)
def test_guess_doc_type(name, mime, expected):
    assert guess_doc_type(name, mime) == expected


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Cash Report Operasional-PT Contoh 2026.xlsx", "Kas Operasional"),
        ("Cash Report BRI-PT Contoh.xlsx", "BRI"),
        ("BNI_Mutasi_Januari_2026.pdf", "BNI"),
        ("Mutasi Jago Januari.pdf", "Bank Jago"),
        ("Mutasi Jago Kantong Operasional Januari 2026.pdf", "Bank Jago"),
        ("Cash Report BNI-PT Lokal Komoditi Indonesia 2026.xlsx", "BNI"),
        ("Mutasi Rekening BRI-Januari 2026.pdf", "BRI"),
        ("Laporan Fabrikasi.pdf", None),
        ("photo_1.jpg", None),
    ],
)
def test_guess_account(name, expected):
    assert guess_account(name) == expected


def test_normalize_same_content_same_id(tmp_path):
    a = tmp_path / "a.jpg"
    b = tmp_path / "b.jpg"
    a.write_bytes(b"\xff\xd8 same")
    b.write_bytes(b"\xff\xd8 same")
    doc_a = normalize({"source": "upload", "path": str(a)})
    doc_b = normalize({"source": "upload", "path": str(b)})
    assert doc_a["id"] == doc_b["id"]
    assert doc_a["doc_type"] == "bukti"


def test_normalize_rejects_unknown(tmp_path):
    with pytest.raises(ValueError):
        normalize({"source": "upload", "path": str(tmp_path / "missing.jpg")})
    text = tmp_path / "notes.txt"
    text.write_bytes(b"x")
    with pytest.raises(ValueError):
        normalize({"source": "upload", "path": str(text)})


def test_intake_node_splits_documents_and_issues(px, dataset):
    state = {"run_id": "r", "period": "2026-01", "inputs": collect_inputs([dataset])}
    out = intake_node(state, runtime_for(px))
    types = sorted(d["doc_type"] for d in out["documents"])
    assert types == [
        "bukti",
        "bukti",
        "cash_report",
        "mutasi",
        "mutasi",
        "policy",
        "policy",
    ]
    codes = sorted(i["code"] for i in out["issues"])
    assert codes == ["duplicate_file", "rejected"]
