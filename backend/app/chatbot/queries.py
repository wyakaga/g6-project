from __future__ import annotations

import json

from app.ledger.categories import BY_NAME, CATEGORIES, key
from app.ledger.repository import ensure_schema, latest_closing, rows
from app.ingestion.store import IngestStore

QUERIES = {
    "laba_rugi": "laba rugi / laba bersih / pendapatan / beban total satu periode",
    "total_per_kategori": "total satu kategori (params: kategori) dalam periode",
    "pengeluaran_terbesar": "5 kategori pengeluaran terbesar dalam periode",
    "total_per_rekening": "uang masuk dan keluar per rekening (params: rekening opsional)",
    "cari_transaksi": "daftar transaksi yang uraiannya mengandung kata kunci (params: kata_kunci)",
}


def resolve_category(text: str | None) -> str | None:
    if not text:
        return None
    wanted = key(text)
    for category in CATEGORIES:
        if key(category.name) == wanted:
            return category.name
    matches = [
        c.name for c in CATEGORIES if wanted in key(c.name) or key(c.name) in wanted
    ]
    return matches[0] if len(matches) == 1 else None


def closing_for(store: IngestStore, period: str | None) -> dict | None:
    ensure_schema(store)
    closing = latest_closing(store, period)
    if closing is not None and not closing.get("invariants_passed"):
        return None
    return closing


def run_query(
    store: IngestStore, query_id: str, params: dict, period: str | None
) -> dict:
    closing = closing_for(store, period)
    if closing is None:
        return {"error": f"belum ada tutup buku untuk periode {period or '(terbaru)'}"}
    run_id, period = closing["run_id"], closing["period"]
    base = {"periode": period}

    if query_id == "laba_rugi":
        pnl = json.loads(closing["pnl"])
        return base | {
            k: pnl[k]
            for k in (
                "revenue",
                "cogs",
                "gross_profit",
                "opex",
                "operating_profit",
                "other_income",
                "other_expense",
                "tax",
                "net_profit",
            )
        }

    if query_id == "total_per_kategori":
        category = resolve_category(params.get("kategori"))
        if category is None:
            return base | {
                "error": f"kategori '{params.get('kategori')}' tidak dikenal",
                "kategori_tersedia": [c.name for c in CATEGORIES],
            }
        found = rows(
            store,
            """SELECT direction, COUNT(*) AS n, SUM(amount) AS total FROM ledger_entries
                               WHERE run_id = ? AND category = ? GROUP BY direction""",
            (run_id, category),
        )
        totals = {r["direction"]: r["total"] for r in found}
        return base | {
            "kategori": category,
            "jumlah_transaksi": sum(r["n"] for r in found),
            "total_keluar": totals.get("out", 0),
            "total_masuk": totals.get("in", 0),
        }

    if query_id == "pengeluaran_terbesar":
        cost_groups = ("cogs", "opex", "other_expense", "tax")
        found = rows(
            store,
            f"""SELECT category, SUM(amount) AS total, COUNT(*) AS n FROM ledger_entries
                                WHERE run_id = ? AND direction = 'out' AND grp IN ({",".join("?" * len(cost_groups))})
                                GROUP BY category ORDER BY total DESC LIMIT 5""",
            (run_id, *cost_groups),
        )
        return base | {
            "pengeluaran_terbesar": [
                {
                    "kategori": r["category"],
                    "total": r["total"],
                    "jumlah_transaksi": r["n"],
                }
                for r in found
            ]
        }

    if query_id == "total_per_rekening":
        account = params.get("rekening")
        sql = """SELECT account, direction, SUM(amount) AS total FROM ledger_entries WHERE run_id = ?"""
        args: tuple = (run_id,)
        if account:
            sql += " AND lower(account) LIKE ?"
            args += (f"%{str(account).lower()}%",)
        result: dict[str, dict] = {}
        for r in rows(store, sql + " GROUP BY account, direction", args):
            result.setdefault(r["account"], {"masuk": 0, "keluar": 0})[
                "masuk" if r["direction"] == "in" else "keluar"
            ] = r["total"]
        return base | {"rekening": result}

    if query_id == "cari_transaksi":
        keyword = str(params.get("kata_kunci") or "").strip()
        if not keyword:
            return base | {"error": "kata kunci kosong"}
        found = rows(
            store,
            """SELECT date, account, direction, amount, category, description FROM ledger_entries
                               WHERE run_id = ? AND lower(description) LIKE ? ORDER BY date LIMIT 10""",
            (run_id, f"%{keyword.lower()}%"),
        )
        return base | {
            "kata_kunci": keyword,
            "jumlah": len(found),
            "total": sum(r["amount"] for r in found),
            "transaksi": found,
        }

    return base | {"error": f"query '{query_id}' tidak ada di daftar"}


def query_menu() -> str:
    categories = ", ".join(c.name for c in CATEGORIES if c.name in BY_NAME)
    lines = [f"- {q}: {d}" for q, d in QUERIES.items()]
    return "\n".join(lines) + f"\nKategori yang ada: {categories}"
