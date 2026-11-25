from __future__ import annotations

import re

from .state import Evidence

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
NUMERIC_DATE_RE = re.compile(r"(\d{1,2})[-/](\d{1,2})[-/](\d{4})")
NAMED_DATE_RE = re.compile(r"(\d{1,2})[\s-]*([A-Za-z]{3,})[\s,-]+(\d{4})")
CURRENCY_AMOUNT_RE = re.compile(r"(?:rp\.?|idr)\s*\d[\d.,]*", re.IGNORECASE)
TIME_RE = re.compile(r"(\d{1,2})[:.](\d{2})(?:[:.](\d{2}))?\s*(am|pm)?", re.IGNORECASE)
AMOUNT_RE = re.compile(r"(?:rp\.?|idr)?\s*(\d[\d.,]*)", re.IGNORECASE)
AMOUNT_LINE_RE = re.compile(r"\s*-?(?:rp\.?|idr)\s*[\d.,]+\s*", re.IGNORECASE)
PAYSLIP_PERIOD_RE = re.compile(r"bulan\s+([a-z]+)\s+(\d{4})", re.IGNORECASE)
WATERMARK_RE = re.compile(r"\b(jago|syariah)\b", re.IGNORECASE)

BNI_LABELS = (
    "rekening tujuan",
    "nama penerima",
    "tanggal transaksi",
    "tanggal",
    "waktu transaksi",
    "waktu",
    "email penerima",
    "bank tujuan",
    "nama pengirim",
    "nominal",
    "fee",
    "total",
    "keterangan",
)
FLIP_LABELS = (
    "penerima",
    "bank penerima",
    "nomor rekening",
    "catatan transfer",
    "pengirim",
    "transfer melalui",
)


def parse_idr(text: str | None) -> int | None:
    if not text:
        return None
    match = AMOUNT_RE.search(text)
    if not match:
        return None
    raw = match[1].rstrip(".,")
    if re.search(r"[.,]\d{2}$", raw) and re.search(r"[.,]", raw[:-3]):
        raw = raw[:-3]
    digits = re.sub(r"\D", "", raw)
    return int(digits) if digits else None


def month_number(name: str) -> int | None:
    return MONTHS.get(name.lower()[:3])


def find_datetime(text: str) -> str | None:
    candidates = []
    for match in NUMERIC_DATE_RE.finditer(text):
        day, month, year = int(match[1]), int(match[2]), int(match[3])
        candidates.append((match.start(), match.end(), year, month, day))
    for match in NAMED_DATE_RE.finditer(text):
        month = month_number(match[2])
        if month:
            candidates.append(
                (match.start(), match.end(), int(match[3]), month, int(match[1]))
            )
    candidates = [c for c in candidates if 1 <= c[3] <= 12 and 1 <= c[4] <= 31]
    if not candidates:
        return None

    _, end, year, month, day = min(candidates)
    value = f"{year}-{month:02d}-{day:02d}"
    time = TIME_RE.search(text[end : end + 40])
    if time:
        hour, minute, second = int(time[1]), int(time[2]), int(time[3] or 0)
        if time[4] and time[4].lower() == "pm" and hour < 12:
            hour += 12
        if hour < 24 and minute < 60 and second < 60:
            value += f"T{hour:02d}:{minute:02d}:{second:02d}"
    return value


def label_of(line: str, labels: tuple[str, ...]) -> str | None:
    lowered = line.lower()
    return next(
        (
            label
            for label in sorted(labels, key=len, reverse=True)
            if lowered.startswith(label)
        ),
        None,
    )


def field(
    lines: list[str], label: str, labels: tuple[str, ...], max_extra_lines: int = 2
) -> str | None:
    for i, line in enumerate(lines):
        if label_of(line, labels) != label:
            continue
        parts = [line[len(label) :].strip(" :")]
        for following in lines[i + 1 : i + 1 + max_extra_lines]:
            if label_of(following, labels):
                break
            parts.append(following.strip())
        value = " ".join(part for part in parts if part)
        return value or None
    return None


def amount_after(lines: list[str], prefixes: tuple[str, ...]) -> int | None:
    for prefix in prefixes:
        for line in lines:
            stripped = line.lstrip("*#:- ")
            if stripped.lower().startswith(prefix):
                rest = stripped[len(prefix) :]
                currency = CURRENCY_AMOUNT_RE.search(rest)
                value = parse_idr(currency[0] if currency else rest)
                if value:
                    return value
    return None


def first_amount_line(lines: list[str]) -> int | None:
    return next(
        (parse_idr(line) for line in lines if AMOUNT_LINE_RE.fullmatch(line)), None
    )


def line_after(lines: list[str], marker: str) -> str | None:
    for i, line in enumerate(lines[:-1]):
        if line.lower().startswith(marker):
            return lines[i + 1].strip()
    return None


CHANNELS = (
    ("flip id", "Flip"),
    ("fliptech", "Flip"),
    ("jago", "Bank Jago"),
    ("bankjatim", "Bank Jatim"),
    ("bank jatim", "Bank Jatim"),
    ("shopeepay", "ShopeePay"),
    ("shopee", "Shopee"),
    ("m-transfer", "BCA"),
    ("bca", "BCA"),
    ("bri", "BRI"),
    ("bni", "BNI"),
    ("bpjs", "BPJS"),
)
COMPANY_ACCOUNTS = {"BRI", "BNI", "Bank Jago"}


def detect_channel(lines: list[str]) -> str | None:
    head = " ".join(lines[:4]).lower()
    return next((channel for keyword, channel in CHANNELS if keyword in head), None)


def evidence(doc_id: str, kind: str, lines: list[str], **fields) -> Evidence:
    base = dict(
        date=None, amount=None, fee=None, total=None, payer=None, payee=None, note=None
    )
    base.update(fields)
    channel = base.pop("channel", None) or detect_channel(lines)
    account = channel if channel in COMPANY_ACCOUNTS else None
    return Evidence(
        id=doc_id, doc_id=doc_id, kind=kind, channel=channel, account=account, **base
    )


def parse_bni_transfer(doc_id: str, lines: list[str]) -> Evidence:
    return evidence(
        doc_id,
        "bukti_transfer",
        lines,
        channel="BNI",
        date=find_datetime("\n".join(lines)),
        amount=parse_idr(field(lines, "nominal", BNI_LABELS, 0)),
        fee=parse_idr(field(lines, "fee", BNI_LABELS, 0)),
        total=parse_idr(field(lines, "total", BNI_LABELS, 0)),
        payer=field(lines, "nama pengirim", BNI_LABELS),
        payee=field(lines, "nama penerima", BNI_LABELS),
        note=field(lines, "keterangan", BNI_LABELS, max_extra_lines=4),
    )


def parse_flip(doc_id: str, lines: list[str]) -> Evidence:
    amount = first_amount_line(lines)
    return evidence(
        doc_id,
        "bukti_transfer",
        lines,
        channel="Flip",
        date=find_datetime("\n".join(lines)),
        amount=amount,
        total=amount,
        payer=field(lines, "pengirim", FLIP_LABELS, 0),
        payee=field(lines, "penerima", FLIP_LABELS, 0),
        note=field(lines, "catatan transfer", FLIP_LABELS, max_extra_lines=2),
    )


def parse_jago(doc_id: str, lines: list[str]) -> Evidence:
    amount = first_amount_line(lines)
    note_lines: list[str] = []
    for i, line in enumerate(lines):
        if line.lower() == "catatan":
            for following in lines[i + 1 :]:
                if following.lower().startswith(("resi ini", "ada pertanyaan")):
                    break
                note_lines.append(following)
            break
    note = " ".join(WATERMARK_RE.sub("", " ".join(note_lines)).split()) or None
    payee = WATERMARK_RE.sub("", lines[1]).strip() if len(lines) > 1 else None
    payer = line_after(lines, "sumber akun")
    return evidence(
        doc_id,
        "bukti_transfer",
        lines,
        channel="Bank Jago",
        date=find_datetime(line_after(lines, "tanggal & waktu") or "\n".join(lines)),
        amount=amount,
        total=amount,
        payer=WATERMARK_RE.sub("", payer).strip() if payer else None,
        payee=payee or None,
        note=note,
    )


def parse_payslip(doc_id: str, lines: list[str]) -> Evidence:
    text = "\n".join(lines)
    period = PAYSLIP_PERIOD_RE.search(text)
    date = None
    if period and month_number(period[1]):
        date = f"{period[2]}-{month_number(period[1]):02d}"
    amount_lines = [line for line in lines if AMOUNT_LINE_RE.fullmatch(line)]
    total = parse_idr(amount_lines[-1]) if amount_lines else None
    title = next((line for line in lines if "slip gaji" in line.lower()), None)
    return evidence(
        doc_id,
        "slip_gaji",
        lines,
        date=date,
        amount=total,
        total=total,
        note=" | ".join(part for part in (title, period[0] if period else None) if part)
        or None,
    )


def parse_generic(doc_id: str, lines: list[str]) -> Evidence:
    text = "\n".join(lines)
    total = amount_after(
        lines, ("total bayar", "total pembayaran", "total", "biaya kirim")
    )
    amount = amount_after(lines, ("total tagihan", "nominal", "jumlah"))
    fee = amount_after(lines, ("biaya admin", "admin bank", "fee"))
    if total is None and amount is None:
        total = first_amount_line(lines)
    if amount is None:
        amount = total
    if total is None:
        total = amount
    if fee is not None and amount == total:
        fee = None
    lowered = text.lower()
    kind = "lainnya"
    if total is not None:
        kind = (
            "bukti_transfer" if ("transfer" in lowered or "trf" in lowered) else "nota"
        )
    note = field(lines, "catatan", ("catatan",), 2) or field(
        lines, "keterangan", ("keterangan",), 2
    )
    return evidence(
        doc_id,
        kind,
        lines,
        date=find_datetime(text),
        amount=amount,
        fee=fee,
        total=total,
        note=note or " ".join(lines[:3]) or None,
    )


def parse_receipt(doc_id: str, lines: list[str]) -> Evidence | None:
    if not lines:
        return None
    head = " ".join(lines[:2]).lower()
    text = "\n".join(lines).lower()
    if "slip gaji" in text:
        return parse_payslip(doc_id, lines)
    if "flip id" in head or "transfer melalui pt fliptech" in text:
        return parse_flip(doc_id, lines)
    if head.startswith("jago"):
        return parse_jago(doc_id, lines)
    if "nominal" in text and "total" in text and "nama penerima" in text:
        return parse_bni_transfer(doc_id, lines)
    return parse_generic(doc_id, lines)
