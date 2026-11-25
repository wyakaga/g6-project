from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime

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
ROW_DATE_RE = re.compile(
    r"^\s*(\d{1,2})\s*[-/ ]\s*(\d{1,2}|[A-Za-z]{3,})\s*[-/ ]\s*(\d{4}|\d{2})(?!\d)"
)
TIME_RE = re.compile(
    r"(?<!\d)(\d{1,2}):(\d{2})(?::(\d{2}))?(?!\d)\s*(?:wib|wita|wit)?", re.IGNORECASE
)
MONEY_RE = re.compile(
    r"(?<![\w.,])([+\-−]?)\s?(?:rp\.?\s?|idr\s?)?"
    r"(\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{2})?|\d+[.,]\d{2}|\d+)(?![\d.,]*\d)"
    r"(\s*(?:db|dr|cr|kr|d|k)\b)?",
    re.IGNORECASE,
)
OUT_MARKERS = ("db", "dr", "d")
IN_MARKERS = ("cr", "kr", "k")
SUMMARY_LABELS = {
    "opening_balance": re.compile(
        r"saldo awal|opening balance|beginning balance", re.IGNORECASE
    ),
    "closing_balance": re.compile(
        r"saldo akhir|closing balance|ending balance", re.IGNORECASE
    ),
    "total_in": re.compile(
        r"total\s+(?:transaksi\s+)?(?:kredit|credit|pemasukan|uang masuk|dana masuk)|mutasi kredit",
        re.IGNORECASE,
    ),
    "total_out": re.compile(
        r"total\s+(?:transaksi\s+)?(?:debet|debit|pengeluaran|uang keluar|dana keluar)|mutasi debet",
        re.IGNORECASE,
    ),
}
NUMERIC_PERIOD_RE = re.compile(
    r"(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})\s*(?:-|s/d|sd|to|sampai)\s*(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})",
    re.IGNORECASE,
)
NAMED_PERIOD_RE = re.compile(r"(\d{1,2})\s*-\s*(\d{1,2})\s+([A-Za-z]{3,})\s+(\d{4})")

StatementRow = tuple[datetime, str, int, int, int | None]


@dataclass
class Money:
    value: int
    sign: int | None
    start: int
    end: int


@dataclass
class RawRow:
    posted_at: datetime
    text: str
    money: list[Money] = field(default_factory=list)


def month_number(token: str) -> int | None:
    if token.isdigit():
        number = int(token)
        return number if 1 <= number <= 12 else None
    return MONTHS.get(token.lower()[:3])


def leading_date(line: str) -> tuple[datetime, int] | None:
    match = ROW_DATE_RE.match(line)
    if not match:
        return None
    month = month_number(match[2])
    year = int(match[3])
    year = year + 2000 if year < 100 else year
    if month is None:
        return None
    try:
        posted = datetime(year, month, int(match[1]))
    except ValueError:
        return None
    return posted, match.end()


def money_tokens(text: str) -> list[Money]:
    tokens: list[Money] = []
    for match in MONEY_RE.finditer(text):
        raw = match[2]
        if re.search(r"[.,]\d{2}$", raw) and (
            len(raw) <= 6 or re.search(r"[.,]", raw[:-3])
        ):
            raw = raw[:-3]
        value = int(re.sub(r"\D", "", raw) or 0)
        sign = None
        if match[1] in ("-", "−"):
            sign = -1
        elif match[1] == "+":
            sign = 1
        marker = (match[3] or "").strip().lower()
        if marker in OUT_MARKERS:
            sign = -1
        elif marker in IN_MARKERS:
            sign = 1
        if not re.search(r"[.,]", match[2]):
            token_text = match.group(0).lstrip()
            attached = re.match(
                r"[+\-−]?(?:rp\.?\s?|idr\s?)?\d", token_text, re.IGNORECASE
            )
            has_marker = bool(match[1]) or bool(
                re.match(r"[+\-−]?(?:rp|idr)", token_text, re.IGNORECASE)
            )
            part_of_date = text[match.end() : match.end() + 1] == "/"
            if not (attached and has_marker) or part_of_date:
                continue
        tokens.append(Money(value, sign, match.start(), match.end()))
    return tokens


def collect_rows(lines: list[str]) -> list[RawRow]:
    rows: list[RawRow] = []
    attach = False
    for line in lines:
        found = leading_date(line)
        if found:
            posted, end = found
            rows.append(RawRow(posted, line[end:]))
            attach = True
        elif any(label.search(line) for label in SUMMARY_LABELS.values()):
            attach = False
        elif rows and attach:
            rows[-1].text += " " + line
    for row in rows:
        time = TIME_RE.search(row.text)
        if time:
            row.posted_at = row.posted_at.replace(
                hour=int(time[1]), minute=int(time[2]), second=int(time[3] or 0)
            )
            row.text = row.text[: time.start()] + " " + row.text[time.end() :]
        row.money = money_tokens(row.text)
    return rows


def describe(row: RawRow) -> str:
    text = row.text
    for token in reversed(row.money):
        text = text[: token.start] + " " + text[token.end :]
    return " ".join(text.split())


def summary_value(lines: list[str], label: re.Pattern) -> int | None:
    for i, line in enumerate(lines):
        if leading_date(line):
            continue
        match = label.search(line)
        if not match:
            continue
        after = money_tokens(line[match.end() :])
        if after:
            return after[0].value
        if i + 1 < len(lines):
            next_line = lines[i + 1]
            is_label = any(other.search(next_line) for other in SUMMARY_LABELS.values())
            following = money_tokens(next_line)
            if following and not leading_date(next_line) and not is_label:
                return following[0].value
    return None


def statement_period(text: str) -> tuple[str | None, str | None]:
    match = NUMERIC_PERIOD_RE.search(text)
    if match:
        start, end = leading_date(match[1]), leading_date(match[2])
        if start and end:
            return start[0].date().isoformat(), end[0].date().isoformat()
    match = NAMED_PERIOD_RE.search(text)
    if match and month_number(match[3]):
        year, month = int(match[4]), month_number(match[3])
        return (
            f"{year}-{month:02d}-{int(match[1]):02d}",
            f"{year}-{month:02d}-{int(match[2]):02d}",
        )
    return None, None


def columnar_summary(lines: list[str]) -> dict[str, int]:
    for i, line in enumerate(lines[:-1]):
        if leading_date(line):
            continue
        hits = sorted(
            (match.start(), key)
            for key, label in SUMMARY_LABELS.items()
            for match in [label.search(line)]
            if match
        )
        if len(hits) < 2 or money_tokens(line):
            continue
        tokens = money_tokens(lines[i + 1])
        if len(tokens) == len(hits):
            return {key: token.value for (_, key), token in zip(hits, tokens)}
    return {}


def parse_summary(lines: list[str]) -> dict | None:
    values = columnar_summary(lines)
    for key, label in SUMMARY_LABELS.items():
        if key not in values:
            values[key] = summary_value(lines, label)
    if any(value is None for value in values.values()):
        return {"partial": True, **values}
    period_start, period_end = statement_period("\n".join(lines))
    return {"period_start": period_start, "period_end": period_end, **values}


def resolve(row: RawRow, previous: int | None) -> tuple[int, bool, int | None] | None:
    if len(row.money) < 2:
        return None

    if previous is not None:
        unsigned_tokens = [m for m in row.money if m.sign is None]
        for balance_token in reversed(unsigned_tokens or row.money):
            for amount_token in row.money:
                if amount_token is balance_token or not amount_token.value:
                    continue
                if abs(balance_token.value - previous) == amount_token.value:
                    return (
                        amount_token.value,
                        balance_token.value < previous,
                        balance_token.value,
                    )

    signed = [m for m in row.money if m.sign is not None and m.value]
    unsigned = [m for m in row.money if m.sign is None]
    if len(signed) == 1 and unsigned:
        amount_token, balance_token = signed[0], unsigned[-1]
        return amount_token.value, amount_token.sign < 0, balance_token.value

    balance_token = row.money[-1]
    others = row.money[:-1]
    candidates = [m for m in others if m.value]
    if len(candidates) == 1 and len(others) >= 2:
        return (
            candidates[0].value,
            others.index(candidates[0]) == 0,
            balance_token.value,
        )
    return None


def parse_generic_statement(
    lines: list[str],
) -> tuple[list[StatementRow], dict | None, list[str]]:
    lines = [line.strip() for line in lines if line and line.strip()]
    summary = parse_summary(lines)
    previous = summary.get("opening_balance") if summary else None

    rows: list[StatementRow] = []
    unreadable: list[str] = []
    for row in collect_rows(lines):
        if not row.money:
            continue
        if (
            re.search(SUMMARY_LABELS["opening_balance"], row.text)
            and len(row.money) <= 1
        ):
            if previous is None and row.money:
                previous = row.money[0].value
            continue
        resolved = resolve(row, previous)
        if resolved is None:
            unreadable.append(
                f"{row.posted_at.date().isoformat()} {describe(row)[:40]}"
            )
            continue
        amount, is_out, balance = resolved
        rows.append(
            (
                row.posted_at,
                describe(row),
                amount if is_out else 0,
                0 if is_out else amount,
                balance,
            )
        )
        previous = balance

    if summary and summary.get("partial"):
        summary = None
    return rows, summary, unreadable
