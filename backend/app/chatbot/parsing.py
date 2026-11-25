from __future__ import annotations

import re
from datetime import date, timedelta

MONTHS = {
    "jan": 1,
    "feb": 2,
    "mar": 3,
    "apr": 4,
    "mei": 5,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "agu": 8,
    "agt": 8,
    "aug": 8,
    "sep": 9,
    "okt": 10,
    "oct": 10,
    "nov": 11,
    "des": 12,
    "dec": 12,
}
AMOUNT_RE = re.compile(
    r"(?:rp\.?\s*)?(\d+(?:[.,]\d+)*)\s*(rb|ribu|k|jt|juta|m|miliar)?(?![\w])",
    re.IGNORECASE,
)
SCALE = {
    "rb": 1_000,
    "ribu": 1_000,
    "k": 1_000,
    "jt": 1_000_000,
    "juta": 1_000_000,
    "m": 1_000_000_000,
    "miliar": 1_000_000_000,
}
QUANTITY_UNITS = re.compile(
    r"^\s*(kg|gr|gram|g|pcs|buah|bks|pack|liter|l|ml|x|orang|paket|lembar)\b",
    re.IGNORECASE,
)
NUMERIC_DATE_RE = re.compile(r"\b(\d{1,2})[/-](\d{1,2})(?:[/-](\d{2,4}))?\b")
NAMED_DATE_RE = re.compile(r"\b(\d{1,2})\s+([a-z]{3,})(?:\s+(\d{4}))?\b", re.IGNORECASE)
PERIOD_RE = re.compile(r"\b(20\d{2})-(\d{2})\b")


def number_value(raw: str, unit: str | None) -> int | None:
    scale = SCALE.get((unit or "").lower(), 1)
    text = raw
    if scale > 1:
        text = text.replace(".", "").replace(",", ".") if "," in text else text
        if re.fullmatch(r"\d+\.\d{1,2}", text):
            return round(float(text) * scale)
        text = text.replace(".", "")
    else:
        if re.fullmatch(r"\d{1,3}([.,]\d{3})+", text):
            text = re.sub(r"[.,]", "", text)
        elif re.fullmatch(r"\d+[.,]\d{1,2}", text):
            return None
    return int(text) * scale if text.isdigit() else None


def parse_amounts(text: str) -> list[int]:
    text = NUMERIC_DATE_RE.sub(" ", text)
    text = re.sub(
        r"\b\d{1,2}\s+(jan|feb|mar|apr|mei|may|jun|jul|agu|agt|aug|sep|okt|oct|nov|des|dec)[a-z]*"
        r"(\s+20\d{2})?\b",
        " ",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(r"\b\d{1,2}[:.]\d{2}\b", " ", text)
    found = []
    for match in AMOUNT_RE.finditer(text):
        if QUANTITY_UNITS.match(text[match.end() :]) and not match[2]:
            continue
        if (
            not match[2]
            and "rp" not in match.group(0).lower()
            and len(re.sub(r"\D", "", match[1])) < 4
        ):
            continue
        value = number_value(match[1], match[2])
        if value:
            found.append(value)
    return found


def parse_date(text: str, today: date) -> date:
    lowered = text.lower()
    if "kemarin lusa" in lowered:
        return today - timedelta(days=2)
    if "kemarin" in lowered:
        return today - timedelta(days=1)
    match = NUMERIC_DATE_RE.search(lowered)
    if match:
        year = int(match[3]) if match[3] else today.year
        year = year + 2000 if year < 100 else year
        try:
            return date(year, int(match[2]), int(match[1]))
        except ValueError:
            pass
    for match in NAMED_DATE_RE.finditer(lowered):
        month = MONTHS.get(match[2][:3])
        if month:
            try:
                return date(
                    int(match[3]) if match[3] else today.year, month, int(match[1])
                )
            except ValueError:
                continue
    return today


def parse_period(text: str, today: date) -> str | None:
    match = PERIOD_RE.search(text)
    if match:
        return f"{match[1]}-{match[2]}"
    lowered = text.lower()
    for name, number in MONTHS.items():
        if re.search(rf"\b{name}\w*\b", lowered) and len(name) == 3:
            year = re.search(r"\b(20\d{2})\b", lowered)
            return f"{year[1] if year else today.year}-{number:02d}"
    if "bulan lalu" in lowered:
        first = today.replace(day=1) - timedelta(days=1)
        return f"{first.year}-{first.month:02d}"
    if "bulan ini" in lowered:
        return f"{today.year}-{today.month:02d}"
    return None
