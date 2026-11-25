from __future__ import annotations

import json
import re

from app.ledger.categories import BY_NAME
from app.llm.client import LlmClient, traced_complete

MONTHS = [
    "Januari",
    "Februari",
    "Maret",
    "April",
    "Mei",
    "Juni",
    "Juli",
    "Agustus",
    "September",
    "Oktober",
    "November",
    "Desember",
]
SCALE = {
    "rb": 1_000,
    "ribu": 1_000,
    "k": 1_000,
    "jt": 1_000_000,
    "juta": 1_000_000,
    "m": 1_000_000_000,
    "miliar": 1_000_000_000,
    "milyar": 1_000_000_000,
}
NUMBER_RE = re.compile(
    r"(?<![\w.,])(rp\.?\s*)?(\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:[.,]\d+)?)"
    r"\s*(%|persen|rb|ribu|jt|juta|miliar|milyar)?(?![\w])",
    re.IGNORECASE,
)
WRITER_PROMPT = (
    "Tulis ringkasan laporan laba rugi bulanan dalam bahasa Indonesia, 2 paragraf singkat untuk pemilik usaha. "
    "Gunakan HANYA angka yang ada di JSON fakta; tulis rupiah lengkap seperti Rp15.250.000. "
    "Jangan menghitung angka baru (tidak boleh persentase, selisih, atau rata-rata yang tidak ada di JSON). "
    "Sebut juga jumlah transaksi yang perlu ditinjau bila ada."
)


def rupiah(value: int) -> str:
    sign = "-" if value < 0 else ""
    return f"{sign}Rp{abs(value):,}".replace(",", ".")


def period_label(period: str) -> str:
    year, month = period.split("-")
    return f"{MONTHS[int(month) - 1]} {year}"


def build_facts(period: str, pnl: dict, counts: dict) -> dict:
    top_costs = [
        (c, v)
        for c, v in pnl["by_category"].items()
        if v > 0 and BY_NAME[c].group not in ("revenue", "other_income")
    ][:5]
    facts = {
        "periode": period_label(period),
        "pendapatan": pnl["revenue"],
        "hpp_bahan_baku": pnl["cogs"],
        "laba_kotor": pnl["gross_profit"],
        "beban_operasional": pnl["opex"],
        "laba_operasional": pnl["operating_profit"],
        "pendapatan_lain": pnl["other_income"],
        "beban_lain": pnl["other_expense"],
        "pajak": pnl["tax"],
        "laba_bersih": pnl["net_profit"],
        "per_kategori": {c: v for c, v in pnl["by_category"].items()},
        "biaya_terbesar": [c for c, _ in top_costs],
        **counts,
    }
    if pnl["revenue"]:
        facts["margin_laba_bersih_persen"] = round(
            100 * pnl["net_profit"] / pnl["revenue"], 1
        )
    return facts


def fact_numbers(facts: dict) -> set[float]:
    values: set[float] = set()

    def walk(value):
        if isinstance(value, bool):
            return
        if isinstance(value, (int, float)):
            values.add(float(value))
            values.add(float(abs(value)))
        elif isinstance(value, dict):
            for v in value.values():
                walk(v)
        elif isinstance(value, (list, tuple)):
            for v in value:
                walk(v)
        elif isinstance(value, str):
            for match in re.findall(r"\d+", value):
                values.add(float(match))

    walk(facts)
    return values


def parse_number(raw: str, unit: str | None) -> float:
    text = raw
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?", text):
        text = text.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?", text):
        text = text.replace(",", "")
    else:
        text = text.replace(",", ".")
    value = float(text)
    return value * SCALE.get((unit or "").lower(), 1)


def unsupported_numbers(text: str, facts: dict) -> list[str]:
    allowed = fact_numbers(facts)
    bad = []
    for match in NUMBER_RE.finditer(text):
        token = match.group(0).strip()
        value = parse_number(match[2], match[3])
        scaled = (match[3] or "").lower() in SCALE
        ok = any(
            abs(value - a) <= (max(1.0, 0.005 * abs(a)) if scaled else 0.05)
            for a in allowed
        )
        if not ok:
            bad.append(token)
    return bad


def template_report(facts: dict) -> str:
    lines = [
        f"Laporan laba rugi {facts['periode']}: pendapatan {rupiah(facts['pendapatan'])}, "
        f"HPP bahan baku {rupiah(facts['hpp_bahan_baku'])}, laba kotor {rupiah(facts['laba_kotor'])}.",
        f"Beban operasional {rupiah(facts['beban_operasional'])}, pendapatan lain {rupiah(facts['pendapatan_lain'])}, "
        f"beban lain {rupiah(facts['beban_lain'])}, pajak {rupiah(facts['pajak'])}; "
        f"laba bersih {rupiah(facts['laba_bersih'])}.",
    ]
    if facts.get("transaksi_ditinjau"):
        lines.append(
            f"Sebanyak {facts['transaksi_ditinjau']} transaksi perlu ditinjau PIC."
        )
    return " ".join(lines)


def write_report(llm: LlmClient, px, facts: dict, feedback: str | None = None) -> str:
    content = (
        WRITER_PROMPT
        + "\n\nJSON fakta:\n"
        + json.dumps(facts, ensure_ascii=False, indent=1)
    )
    if feedback:
        content += f"\n\nPerbaiki: angka berikut tidak ada di fakta dan tidak boleh dipakai: {feedback}"
    return traced_complete(
        px,
        "report_writer",
        llm,
        [{"role": "user", "content": content}],
        max_tokens=6000,
    ).text
