"""Evaluators for LLM and RAG responses: faithfulness, relevancy, hallucination, completeness."""

from __future__ import annotations

import json
import re
from typing import Any

from app.closing.report import NUMBER_RE, fact_numbers, parse_number
from app.judgment.jev_client import Judge, Question
from app.llm.client import LlmClient, parse_json
from .schemas import EvalScenario, MetricScore

# Regex to strip citation brackets like [1], [2] and menu numbers like (1), (2)
CITATION_RE = re.compile(r"\[\d+\]")
MENU_INDEX_RE = re.compile(r"\(\d+\)")
SCALE_KEYWORDS = {"rb", "ribu", "k", "jt", "juta", "m", "miliar", "milyar"}


def sanitize_text_for_numbers(text: str) -> str:
    """Remove citation marks [n] and menu indices (n) before number extraction."""
    cleaned = CITATION_RE.sub(" ", text)
    return MENU_INDEX_RE.sub(" ", cleaned)


def extract_numbers_from_text(text: str) -> list[tuple[str, float]]:
    """Extract numeric tokens and their parsed float values from text."""
    cleaned = sanitize_text_for_numbers(text)
    extracted: list[tuple[str, float]] = []
    for match in NUMBER_RE.finditer(cleaned):
        token = match.group(0).strip()
        try:
            val = parse_number(match[2], match[3])
            extracted.append((token, val))
        except (ValueError, TypeError):
            continue
    return extracted


def build_allowed_numbers(
    state: dict[str, Any],
    question: str,
    scenario: EvalScenario,
) -> set[float]:
    """Collect all valid numbers from facts, entries, retrieved context, and user question."""
    allowed: set[float] = set()

    # Numbers from query facts
    facts = state.get("facts")
    if isinstance(facts, dict):
        allowed |= fact_numbers(facts)

    # Numbers from catat entry
    entry = state.get("entry")
    if isinstance(entry, dict):
        allowed |= fact_numbers(entry)

    # Numbers from retrieved context
    retrieved = state.get("retrieved_context") or []
    for item in retrieved:
        if isinstance(item, dict):
            content = str(item.get("content") or "")
            for _, val in extract_numbers_from_text(content):
                allowed.add(val)
                allowed.add(abs(val))
            meta = item.get("metadata")
            if isinstance(meta, dict):
                allowed |= fact_numbers(meta)

    # User input numbers in the question itself
    for _, val in extract_numbers_from_text(question):
        allowed.add(val)
        allowed.add(abs(val))

    # Period and date numbers (e.g. 2026, 01, 15)
    for p in (scenario.period, state.get("period"), scenario.today):
        if p:
            for part in re.findall(r"\d+", str(p)):
                try:
                    val = float(part)
                    allowed.add(val)
                except ValueError:
                    pass

    if isinstance(facts, dict) and facts.get("periode"):
        for part in re.findall(r"\d+", str(facts["periode"])):
            try:
                allowed.add(float(part))
            except ValueError:
                pass

    # Scenario expected numbers
    for num in scenario.expected_numbers:
        allowed.add(float(num))
        allowed.add(abs(float(num)))

    return allowed


def evaluate_numbers(
    answer: str,
    state: dict[str, Any],
    question: str,
    scenario: EvalScenario,
) -> tuple[list[str], list[str]]:
    """Return (all_number_tokens, unsupported_number_tokens)."""
    extracted = extract_numbers_from_text(answer)
    all_tokens = [tok for tok, _ in extracted]
    allowed = build_allowed_numbers(state, question, scenario)
    forbidden = {float(x) for x in scenario.forbidden_numbers}

    unsupported: list[str] = []
    for token, val in extracted:
        # Strictly check forbidden numbers
        if any(abs(val - f) <= 0.05 for f in forbidden):
            unsupported.append(token)
            continue
        is_allowed = any(
            abs(val - a) <= (max(1.0, 0.005 * abs(a)) if abs(val) >= 1000 else 0.05)
            for a in allowed
        )
        if not is_allowed:
            unsupported.append(token)

    return all_tokens, unsupported


def extract_claims(
    answer: str, question: str = "", llm: LlmClient | None = None
) -> list[str]:
    """Extract atomic factual claims from the answer."""
    # Strip trailing bibliography / sources section before extracting claims
    cleaned = re.split(r"\n\s*Sumber:\s*\n", answer, flags=re.IGNORECASE)[0]
    cleaned_answer = CITATION_RE.sub("", cleaned).strip()
    if not cleaned_answer:
        return []

    if llm is not None:
        prompt = (
            "Ekstrak pernyataan/klaim faktual spesifik dari teks jawaban berikut.\n"
            "Abaikan salam, sapaan pembuka, atau ucapan kesopanan.\n"
            'Format balasan HARUS JSON: {"claims": ["klaim 1", "klaim 2"]}\n\n'
            f"Pertanyaan: {question}\n"
            f"Jawaban: {cleaned_answer}"
        )
        try:
            res = llm.complete(
                [{"role": "user", "content": prompt}],
                max_tokens=2000,
                json_mode=True,
            )
            data = parse_json(res.text)
            claims = data.get("claims", [])
            if isinstance(claims, list) and claims:
                return [str(c).strip() for c in claims if str(c).strip()]
        except Exception:
            pass

    # Deterministic fallback sentence splitting (protects decimal / thousand dots in numbers)
    raw_sentences = [
        s.strip()
        for s in re.split(r"(?:\.(?:\s+|$))|[\n;]+", cleaned_answer)
        if len(s.strip()) > 5
    ]
    # Filter polite boilerplate
    filtered = [
        s
        for s in raw_sentences
        if not s.lower().startswith(("halo", "terima kasih", "semoga membantu"))
    ]
    return filtered or raw_sentences


def verify_claims_with_judge(
    claims: list[str],
    context_str: str,
    judge: Judge,
) -> list[tuple[str, bool, str]]:
    """Verify claims using Jev typed judge."""
    results: list[tuple[str, bool, str]] = []
    for i, claim in enumerate(claims):
        q = Question(
            key=f"claim_{i}",
            instructions=f"Apakah klaim berikut didukung oleh konteks sumber?\nKlaim: {claim}",
            criteria={
                "yes": "Klaim didukung atau dibenarkan oleh konteks",
                "no": "Klaim tidak didukung, tidak ada di konteks, atau bertentangan",
            },
        )
        try:
            judgment = judge.judge(
                state=f"Konteks sumber:\n{context_str}", questions=[q]
            )
            ans = judgment.answers.get(f"claim_{i}")
            supported = bool(ans and ans.choice == "yes")
            conf = ans.confidence if ans else 0.0
            results.append((claim, supported, f"jev:{conf:.2f}"))
        except Exception as err:
            results.append((claim, False, f"jev_err:{err}"))
    return results


def verify_claims_with_llm(
    claims: list[str],
    context_str: str,
    llm: LlmClient,
) -> list[tuple[str, bool, str]]:
    """Verify claims using DeepSeek/LLM-as-a-judge."""
    prompt = (
        "Verifikasi apakah setiap klaim berikut DIDUKUNG oleh teks konteks sumber yang diberikan.\n"
        "Klaim penolakan (misalnya 'data tidak tersedia' saat konteks memang kosong/error) "
        "dinyatakan supported = true.\n"
        "Klaim yang mengarang angka atau fakta yang tidak ada dinyatakan supported = false.\n"
        'Balas JSON: {"verifications": [{"claim": "...", "supported": true|false, "reason": "..."}]}\n\n'
        f"Konteks sumber:\n{context_str}\n\n"
        f"Klaim untuk diverifikasi:\n{json.dumps(claims, ensure_ascii=False)}"
    )
    try:
        res = llm.complete(
            [{"role": "user", "content": prompt}],
            max_tokens=3000,
            json_mode=True,
        )
        data = parse_json(res.text)
        verifications = data.get("verifications", [])
        if isinstance(verifications, list) and len(verifications) == len(claims):
            return [
                (
                    c,
                    bool(v.get("supported", False)),
                    str(v.get("reason", "")),
                )
                for c, v in zip(claims, verifications)
            ]
    except Exception:
        pass

    return [(c, False, "llm_judge_unavailable") for c in claims]


def verify_claims_offline(
    claims: list[str],
    context_str: str,
    is_refusal: bool,
) -> list[tuple[str, bool, str]]:
    """Deterministic lexical verification when running without models."""
    results: list[tuple[str, bool, str]] = []
    context_lower = context_str.lower()
    for claim in claims:
        cl_lower = claim.lower()
        if is_refusal and any(
            w in cl_lower for w in ("tidak", "belum", "tidak ada", "bukan", "maaf")
        ):
            results.append((claim, True, "offline_refusal_grounded"))
            continue
        words = [w for w in re.findall(r"\w+", cl_lower) if len(w) >= 4]
        overlap = sum(1 for w in words if w in context_lower)
        ratio = overlap / max(len(words), 1)
        supported = ratio >= 0.4
        results.append((claim, supported, f"offline_overlap:{ratio:.2f}"))
    return results


def serialize_retrieved_context(retrieved: list[dict[str, Any]]) -> str:
    """Format retrieved context items into a readable prompt block."""
    if not retrieved:
        return "(Konteks kosong / tidak ada data yang diambil)"
    lines = []
    for item in retrieved:
        st = item.get("source_type", "context")
        label = item.get("label", "")
        content = item.get("content", "")
        lines.append(f"[{st} | {label}]\n{content}")
    return "\n\n".join(lines)


def evaluate_faithfulness(
    claims_verified: list[tuple[str, bool, str]],
) -> MetricScore:
    """Fraction of claims supported by the retrieved context."""
    if not claims_verified:
        return MetricScore(score=1.0, details={"reason": "no_claims_to_verify"})
    supported = sum(1 for _, sup, _ in claims_verified if sup)
    score = supported / len(claims_verified)
    return MetricScore(
        score=round(score, 4),
        details={
            "total_claims": len(claims_verified),
            "supported_claims": supported,
            "verifications": [
                {"claim": c, "supported": s, "reason": r} for c, s, r in claims_verified
            ],
        },
    )


def evaluate_hallucination(
    claims_verified: list[tuple[str, bool, str]],
    all_numbers: list[str],
    unsupported_numbers: list[str],
) -> MetricScore:
    """Compute hallucination rate (0.0 = clean, 1.0 = severe hallucination).

    Combines claim hallucination rate and unsupported numbers rate via max-gate:
    max(claim_hallucination_rate, number_hallucination_rate).
    """
    total_claims = len(claims_verified)
    unsupported_claims = sum(1 for _, sup, _ in claims_verified if not sup)
    claim_hallucination_rate = (
        (unsupported_claims / total_claims) if total_claims > 0 else 0.0
    )

    total_numbers = len(all_numbers)
    number_hallucination_rate = (
        (len(unsupported_numbers) / total_numbers) if total_numbers > 0 else 0.0
    )

    # Max-gate ensures neither dilution nor false security
    score = max(claim_hallucination_rate, number_hallucination_rate)

    return MetricScore(
        score=round(score, 4),
        details={
            "claim_hallucination_rate": round(claim_hallucination_rate, 4),
            "number_hallucination_rate": round(number_hallucination_rate, 4),
            "unsupported_claims": unsupported_claims,
            "total_claims": total_claims,
            "unsupported_numbers": unsupported_numbers,
            "all_numbers": all_numbers,
        },
    )


def evaluate_answer_relevancy(
    question: str,
    answer: str,
    scenario: EvalScenario,
    state: dict[str, Any],
    llm: LlmClient | None,
) -> MetricScore:
    """Score how directly and appropriately the response answers the question."""
    cleaned_answer = answer.strip()
    if not cleaned_answer:
        return MetricScore(score=0.0, details={"reason": "empty_answer"})

    if llm is not None:
        prompt = (
            "Nilai seberapa relevan dan tepat jawaban asisten terhadap pertanyaan pengguna dari skala 0.0 - 1.0.\n"
            "- 1.0: Jawaban menjawab pertanyaan dengan tepat sasaran, ATAU melakukan penolakan jujur yang tepat "
            "(misalnya menolak permintaan data stok/SKU yang memang tidak ada di sistem).\n"
            "- 0.5: Jawaban menjawab sebagian tetapi berbelit-belit, atau kurang sesuai sasaran.\n"
            "- 0.0: Jawaban sama sekali tidak relevan, salah kaprah, atau mengabaikan inti pertanyaan.\n"
            'Format balasan HARUS JSON: {"score": 0.0-1.0, "reason": "penjelasan singkat"}\n\n'
            f"Pertanyaan: {question}\n"
            f"Kategori Skenario: {scenario.category}\n"
            f"Ekspektasi Penolakan (Refusal): {'Ya' if scenario.expected_refusal else 'Tidak'}\n"
            f"Jawaban Asisten:\n{cleaned_answer}"
        )
        try:
            res = llm.complete(
                [{"role": "user", "content": prompt}],
                max_tokens=1000,
                json_mode=True,
            )
            data = parse_json(res.text)
            val = float(data.get("score", 0.0))
            clamped = max(0.0, min(1.0, val))
            return MetricScore(
                score=round(clamped, 4),
                details={"judge": "llm", "reason": str(data.get("reason", ""))},
            )
        except Exception as err:
            pass

    # Deterministic rubric fallback
    score = 1.0
    reasons = []
    intent = state.get("intent")

    if scenario.expected_intent and intent != scenario.expected_intent:
        score -= 0.3
        reasons.append(f"intent_mismatch:{intent}!={scenario.expected_intent}")

    lower = cleaned_answer.lower()
    has_refusal_word = any(
        w in lower for w in ("tidak", "belum", "maaf", "tidak ada", "bukan")
    )

    if scenario.expected_refusal:
        if has_refusal_word:
            reasons.append("appropriate_refusal")
        else:
            score -= 0.5
            reasons.append("failed_expected_refusal")
    else:
        if (
            scenario.category == "cari"
            and "sumber:" not in lower
            and "[1]" not in answer
        ):
            score -= 0.2
            reasons.append("missing_citation")

    score = max(0.0, min(1.0, score))
    return MetricScore(
        score=round(score, 4),
        details={"judge": "deterministic_offline", "notes": ", ".join(reasons) or "ok"},
    )


def evaluate_completeness(
    answer: str,
    scenario: EvalScenario,
    llm: LlmClient | None,
) -> MetricScore:
    """Measure coverage of expected key points."""
    key_points = scenario.expected_key_points
    if not key_points:
        return MetricScore(score=1.0, details={"reason": "no_key_points_required"})

    if llm is not None:
        prompt = (
            "Periksa apakah poin-poin kunci berikut telah tercakup dalam jawaban asisten.\n"
            'Format balasan HARUS JSON: {"covered_points": ["point1", ...], "missing_points": ["point2", ...]}\n\n'
            f"Poin kunci yang diharapkan:\n{json.dumps(key_points, ensure_ascii=False)}\n\n"
            f"Jawaban Asisten:\n{answer}"
        )
        try:
            res = llm.complete(
                [{"role": "user", "content": prompt}],
                max_tokens=2000,
                json_mode=True,
            )
            data = parse_json(res.text)
            covered = data.get("covered_points", [])
            if isinstance(covered, list):
                score = len(covered) / len(key_points)
                return MetricScore(
                    score=round(max(0.0, min(1.0, score)), 4),
                    details={
                        "judge": "llm",
                        "covered": covered,
                        "missing": data.get("missing_points", []),
                    },
                )
        except Exception:
            pass

    # Deterministic fallback check
    lower = answer.lower()
    covered_det = []
    missing_det = []
    for kp in key_points:
        # Check if full phrase or tokens match
        kp_lower = kp.lower()
        if kp_lower in lower:
            covered_det.append(kp)
        else:
            tokens = [t for t in re.findall(r"\w+", kp_lower) if len(t) > 2]
            if tokens and all(t in lower for t in tokens):
                covered_det.append(kp)
            else:
                missing_det.append(kp)

    score_det = len(covered_det) / len(key_points)
    return MetricScore(
        score=round(score_det, 4),
        details={
            "judge": "deterministic_offline",
            "covered": covered_det,
            "missing": missing_det,
        },
    )
