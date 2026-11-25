from __future__ import annotations

import contextvars
import json
import re
from concurrent.futures import ThreadPoolExecutor

from app.ledger.categories import (
    BY_NAME,
    CATEGORIES,
    FALLBACK,
    fits_direction,
    prompt_list,
)
from app.judgment.jev_client import Answer, Judge, Question, traced_judge
from app.llm.client import LlmClient, parse_json, traced_complete

from .state import Transaction

BATCH_SIZE = 12
RULES: tuple[tuple[str, str, str, float], ...] = (
    (r"interest on account|\bbunga\b", "in", "Pendapatan Bunga", 0.99),
    (r"^tax$|\bpajak\b|\bmpn\b|bpjs", "out", "Pajak", 0.9),
    (
        r"admin rekening|biaya admin|biaya adm\b|biaya transfer",
        "out",
        "Biaya Admin Bank",
        0.95,
    ),
)
SYSTEM = (
    "Kamu mengkategorikan transaksi keuangan PT Lokal Komoditi Indonesia (produsen pangan lokal: mocaf, mie, "
    "bumbu). Pilih SATU kategori dari daftar tertutup berikut untuk tiap transaksi. Arah [in]/[out] wajib cocok. "
    "Jika tidak yakin, pilih 'Lain-lain' dengan confidence rendah. Jangan mengarang kategori di luar daftar.\n\n"
    "{categories}\n\n"
    'Balas JSON: {{"items": [{{"id": "...", "category": "...", "confidence": 0.0-1.0, '
    '"reason": "alasan singkat"}}]}}'
)
JEV_INSTRUCTIONS = (
    "Pilih satu kategori pembukuan untuk transaksi PT Lokal Komoditi Indonesia (produsen pangan lokal: mocaf, "
    "mie, bumbu). Pakai uraian bank dan catatan bukti. Jika tidak ada yang jelas cocok, pilih Lain-lain."
)


def learned_key(transaction: Transaction) -> str | None:
    notes = [n for n in transaction["notes"] if n and n != transaction["description"]]
    words = re.findall(r"[a-z]{3,}", " ".join(notes).lower())
    return " ".join(words[:6]) if len(words) >= 2 else None


def assign(
    t: Transaction,
    category: str,
    confidence: float,
    source: str,
    reason: str | None = None,
) -> None:
    if category not in BY_NAME:
        category, confidence = FALLBACK, 0.0
    if not fits_direction(category, t["direction"]):
        confidence = min(confidence, 0.3)
        reason = f"{reason or ''} (arah {t['direction']} tidak cocok dengan kategori)".strip()
    t["category"], t["confidence"], t["category_source"], t["reason"] = (
        category,
        confidence,
        source,
        reason,
    )


def apply_rules(
    transactions: list[Transaction], learned: dict[str, str]
) -> list[Transaction]:
    pending = []
    for t in transactions:
        if t["kind"] == "internal_transfer":
            assign(t, "Transfer Antar Rekening", 1.0, "rule", t["reason"])
            continue
        if t["kind"] == "fee":
            assign(t, "Biaya Admin Flip", 1.0, "rule", "selisih transfer Flip vs bukti")
            continue
        text = t["description"].lower()
        rule = next(
            (r for r in RULES if r[1] == t["direction"] and re.search(r[0], text)), None
        )
        if rule:
            assign(t, rule[2], rule[3], "rule", f"pola '{rule[0]}'")
            continue
        key = learned_key(t)
        if key and key in learned and fits_direction(learned[key], t["direction"]):
            assign(t, learned[key], 0.95, "rule", "aturan dari tinjauan PIC sebelumnya")
            continue
        if t["book_category"]:
            assign(t, t["book_category"], 0.9, "cash_report", "kategori di Cash Report")
            continue
        pending.append(t)
    return pending


def describe_for_llm(t: Transaction) -> dict:
    return {
        "id": t["id"],
        "arah": t["direction"],
        "nominal": t["amount"],
        "tanggal": t["date"],
        "rekening": t["account"],
        "uraian_bank": t["description"],
        "catatan": [n for n in t["notes"] if n and n != t["description"]][:4],
    }


def ask_batch(
    llm: LlmClient, px, system: str, batch: list[Transaction], errors: list[str]
) -> dict[str, dict]:
    payload = json.dumps([describe_for_llm(t) for t in batch], ensure_ascii=False)
    try:
        result = traced_complete(
            px,
            "categorize",
            llm,
            [
                {"role": "system", "content": system},
                {"role": "user", "content": payload},
            ],
            max_tokens=16000,
            json_mode=True,
        )
        if result.truncated:
            raise ValueError("answer truncated")
        parsed = parse_json(result.text)
        items = parsed.get("items", []) if isinstance(parsed, dict) else parsed
        return {a["id"]: a for a in items if isinstance(a, dict) and "id" in a}
    except Exception as error:
        if len(batch) > 1:
            half = len(batch) // 2
            return ask_batch(llm, px, system, batch[:half], errors) | ask_batch(
                llm, px, system, batch[half:], errors
            )
        errors.append(f"{batch[0]['id']}: {type(error).__name__}: {error}")
        return {}


def categorize_with_llm(
    llm: LlmClient, px, transactions: list[Transaction]
) -> list[str]:
    errors: list[str] = []
    system = SYSTEM.format(categories=prompt_list())
    for start in range(0, len(transactions), BATCH_SIZE):
        batch = transactions[start : start + BATCH_SIZE]
        answers = ask_batch(llm, px, system, batch, errors)
        for t in batch:
            answer = answers.get(t["id"])
            if answer is None:
                assign(t, FALLBACK, 0.0, "fallback", "LLM tidak menjawab")
                continue
            try:
                confidence = max(0.0, min(1.0, float(answer.get("confidence", 0))))
            except (TypeError, ValueError):
                confidence = 0.0
            assign(
                t,
                str(answer.get("category", FALLBACK)),
                confidence,
                "llm",
                answer.get("reason"),
            )
    return errors


def jev_state(t: Transaction) -> str:
    direction = "masuk" if t["direction"] == "in" else "keluar"
    amount = f"{t['amount']:,}".replace(",", ".")
    lines = [
        f"Transaksi uang {direction} di rekening {t['account']}, tanggal {t['date']}, nominal Rp{amount}",
        f"Uraian bank: {t['description']}",
    ]
    notes = [n for n in t["notes"] if n and n != t["description"]][:4]
    if notes:
        lines.append("Catatan (bukti/cash report): " + " | ".join(notes))
    return "\n".join(lines)


def jev_question(t: Transaction) -> Question:
    criteria = {
        c.name: c.description
        for c in CATEGORIES
        if fits_direction(c.name, t["direction"])
    }
    return Question(key="category", instructions=JEV_INSTRUCTIONS, criteria=criteria)


def jev_reason(answer: Answer) -> str:
    ranked = sorted(answer.probabilities.items(), key=lambda item: -item[1])
    others = [
        f"{name} {p:.2f}" for name, p in ranked if name != answer.choice and p >= 0.05
    ][:2]
    return f"Jev {answer.confidence:.2f}" + (
        f"; alternatif: {', '.join(others)}" if others else ""
    )


def judge_one(judge: Judge, px, t: Transaction) -> Answer:
    question = jev_question(t)
    answer = traced_judge(
        px, "jev.classify", judge, jev_state(t), [question]
    ).answers.get("category")
    if answer is None:
        raise ValueError("no category answer")
    return answer


def categorize_with_judge(
    judge: Judge, px, transactions: list[Transaction], workers: int = 8
) -> list[str]:
    errors: list[str] = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {
            t["id"]: pool.submit(
                contextvars.copy_context().run, judge_one, judge, px, t
            )
            for t in transactions
        }
    for t in transactions:
        try:
            answer = futures[t["id"]].result()
        except Exception as error:
            errors.append(f"{t['id']}: {type(error).__name__}: {error}")
            assign(t, FALLBACK, 0.0, "fallback", "Jev tidak menjawab")
            continue
        if answer.choice not in jev_question(t).criteria:
            assign(
                t,
                FALLBACK,
                0.0,
                "fallback",
                f"Jev memilih di luar daftar: {answer.choice}",
            )
            continue
        assign(t, answer.choice, answer.confidence, "jev", jev_reason(answer))
    return errors


def needs_review(t: Transaction) -> bool:
    category = BY_NAME.get(t["category"] or "")
    return category is None or (t["confidence"] or 0) < category.threshold
