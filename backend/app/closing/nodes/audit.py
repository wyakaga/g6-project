from __future__ import annotations

import hashlib
import json
from pathlib import Path

from langgraph.runtime import Runtime
from openpyxl import Workbook

from app.ingestion.store import now

from ..context import ClosingContext
from app.ledger.repository import save_closing
from ..state import ClosingState

PNL_ROWS = [
    ("Pendapatan", "revenue"),
    ("HPP / Bahan Baku", "cogs"),
    ("Laba Kotor", "gross_profit"),
    ("Beban Operasional", "opex"),
    ("Laba Operasional", "operating_profit"),
    ("Pendapatan Lain", "other_income"),
    ("Beban Lain", "other_expense"),
    ("Pajak", "tax"),
    ("Laba Bersih", "net_profit"),
]


def write_workbook(path: Path, state: ClosingState) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Laba Rugi"
    ws.append(["Periode", state["period"]])
    for label, key in PNL_ROWS:
        ws.append([label, state.get("pnl", {}).get(key)])
    ws.append([])
    ws.append(["Kategori", "Jumlah"])
    for category, value in state.get("pnl", {}).get("by_category", {}).items():
        ws.append([category, value])

    ledger = wb.create_sheet("Ledger")
    ledger.append(
        [
            "Tanggal",
            "Rekening",
            "Arah",
            "Nominal",
            "Kategori",
            "Grup",
            "Keterangan",
            "Sumber kategori",
            "Confidence",
            "Bukti",
            "Baris bank",
        ]
    )
    for e in state.get("ledger", []):
        ledger.append(
            [
                e["date"],
                e["account"],
                e["direction"],
                e["amount"],
                e["category"],
                e["group"],
                e["description"],
                e["category_source"],
                e["confidence"],
                ", ".join(e["evidence_ids"]),
                e["bank_line_id"],
            ]
        )

    issues = wb.create_sheet("Temuan")
    issues.append(["Kode", "Dokumen", "Pesan"])
    for i in state.get("issues", []):
        issues.append([i["code"], i["doc_id"], i["message"]])

    checks = wb.create_sheet("Invarian")
    checks.append(["Cek", "Lolos", "Detail"])
    for i in state.get("invariants", []):
        checks.append([i["name"], "ya" if i["passed"] else "TIDAK", i["detail"]])
    wb.save(path)


def audit(state: ClosingState, runtime: Runtime[ClosingContext]) -> dict:
    folder = Path(runtime.context.packet_dir) / state["run_id"]
    folder.mkdir(parents=True, exist_ok=True)
    with runtime.context.px.tool("audit_packet") as span:
        packet = {
            "run_id": state["run_id"],
            "period": state["period"],
            "created_at": now(),
            "pnl": state.get("pnl"),
            "invariants": state.get("invariants", []),
            "report": state.get("report"),
            "verdict": state.get("verdict"),
            "transactions": state.get("transactions", []),
            "issues": state.get("issues", []),
            "sources": {
                "bank_lines": len(state.get("bank_lines", [])),
                "book_entries": len(state.get("book_entries", [])),
                "evidences": len(state.get("evidences", [])),
            },
        }
        body = json.dumps(packet, ensure_ascii=False, indent=1, default=str)
        packet["sha256"] = hashlib.sha256(body.encode()).hexdigest()
        (folder / "packet.json").write_text(
            json.dumps(packet, ensure_ascii=False, indent=1, default=str),
            encoding="utf-8",
        )
        passed = all(i["passed"] for i in state.get("invariants", []))
        if passed:
            write_workbook(folder / f"laporan_{state['period']}.xlsx", state)
        result = {**state, "packet_path": str(folder)}
        save_closing(runtime.context.store, result)
        span.set_attribute("ctb.sha256", packet["sha256"])
    return {"packet_path": str(folder)}
