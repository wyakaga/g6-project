"""Persona for the Lokality chat assistant.

Kept in one module so every node greets and answers as the same assistant
instead of a nameless capability menu.
"""

from __future__ import annotations

import re

NAME = "Loka"

PERSONA = (
    f"Kamu adalah {NAME}, asisten tutup buku PT Lokal Komoditi Indonesia (Lokality). "
    "Jawab dalam bahasa Indonesia, ringkas, sopan, tanpa basa-basi."
)

INTRO = (
    f"Saya {NAME}, asisten tutup buku PT Lokal Komoditi Indonesia. "
    "Saya bantu tiga hal: menghitung angka pembukuan, mencari aturan di SOP/Q&A, "
    "dan mencatat transaksi. Contoh: 'berapa laba bersih Januari 2026?', "
    "'biaya admin bank masuk kategori apa?', 'catat beli kardus 175rb hari ini'."
)

IDENTITY_RE = re.compile(
    r"\b(nama(mu|nya)?|siapa\s+(kamu|anda|kau|ini)|kamu\s+siapa|anda\s+siapa|"
    r"who\s+are\s+you|perkenalkan\s+diri)\b",
    re.I,
)

GREETING_RE = re.compile(
    r"^(hai|hi|hallo|halo|hello|hey|pagi|siang|sore|malam|assalamu)",
    re.I,
)


def greeting_answer(message: str) -> str | None:
    """Answer identity or greeting messages with the persona line.

    Args:
        message: Raw user message.

    Returns:
        A short self-introduction, or None when the message is neither.
    """
    text = (message or "").strip()
    if not text:
        return None
    if IDENTITY_RE.search(text):
        return INTRO
    if GREETING_RE.match(text):
        return f"Halo! {INTRO}"
    return None
