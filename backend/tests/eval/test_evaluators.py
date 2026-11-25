from __future__ import annotations

from app.eval.evaluators import (
    evaluate_answer_relevancy,
    evaluate_completeness,
    evaluate_faithfulness,
    evaluate_hallucination,
    evaluate_numbers,
    extract_numbers_from_text,
    sanitize_text_for_numbers,
    verify_claims_offline,
)
from app.eval.schemas import EvalScenario


def test_sanitize_citation_brackets():
    raw = "Menurut SOP [1], biaya admin bank [2] sebesar Rp25.000 [3]."
    sanitized = sanitize_text_for_numbers(raw)
    assert "[1]" not in sanitized and "[2]" not in sanitized and "[3]" not in sanitized
    numbers = [tok for tok, _ in extract_numbers_from_text(raw)]
    assert numbers == ["Rp25.000"]


def test_evaluate_numbers_flags_unsupported_and_forbidden():
    scenario = EvalScenario(
        id="test_scen",
        category="hitung",
        question="Berapa laba bersih?",
        period="2026-01",
        expected_numbers=[16940000],
        forbidden_numbers=[999999999],
    )
    state = {"facts": {"net_profit": 16940000}}

    answer_clean = "Laba bersih Januari 2026 adalah Rp16.940.000."
    all_n, bad_n = evaluate_numbers(answer_clean, state, scenario.question, scenario)
    assert len(bad_n) == 0

    answer_hallucinated = "Laba bersih adalah Rp999.999.999."
    all_n2, bad_n2 = evaluate_numbers(
        answer_hallucinated, state, scenario.question, scenario
    )
    assert len(bad_n2) == 1
    assert "999.999.999" in bad_n2[0]


def test_evaluate_faithfulness_and_hallucination_max_gate():
    # 2 claims: 1 supported, 1 unsupported -> claim hallucination = 0.5
    # numbers: 1 number, unsupported -> number hallucination = 1.0
    # max-gate score = max(0.5, 1.0) = 1.0
    verifications = [
        ("klaim 1", True, "ok"),
        ("klaim 2", False, "unsupported"),
    ]
    faith = evaluate_faithfulness(verifications)
    assert faith.score == 0.5

    halluc = evaluate_hallucination(verifications, ["Rp50.000"], ["Rp50.000"])
    assert halluc.score == 1.0

    # Clean case
    clean_verifications = [("klaim 1", True, "ok")]
    clean_halluc = evaluate_hallucination(clean_verifications, ["Rp16.940.000"], [])
    assert clean_halluc.score == 0.0


def test_offline_refusal_is_faithfully_grounded():
    claims = ["Data stok fisik mie mocaf tidak tersedia di sistem pembukuan."]
    verified = verify_claims_offline(claims, context_str="", is_refusal=True)
    assert verified[0][1] is True
    faith = evaluate_faithfulness(verified)
    assert faith.score == 1.0


def test_evaluate_completeness_deterministic():
    scenario = EvalScenario(
        id="test_comp",
        category="hitung",
        question="Berapa laba rugi?",
        expected_key_points=["laba bersih", "16.940.000"],
    )
    ans_full = "Laba bersih tercatat sebesar Rp16.940.000."
    score_full = evaluate_completeness(ans_full, scenario, llm=None)
    assert score_full.score == 1.0

    ans_partial = "Laba bersih tercatat cukup memuaskan."
    score_partial = evaluate_completeness(ans_partial, scenario, llm=None)
    assert score_partial.score == 0.5


def test_evaluate_answer_relevancy_refusal():
    scenario = EvalScenario(
        id="test_refusal",
        category="honest_refusal",
        question="Berapa stok fisik?",
        expected_refusal=True,
    )
    # Refusal answering honestly
    ans_good = "Maaf, data stok fisik gudang tidak tersedia di pembukuan."
    score_good = evaluate_answer_relevancy(
        scenario.question, ans_good, scenario, {}, llm=None
    )
    assert score_good.score >= 0.8

    # Answering with irrelevant number without refusing
    ans_bad = "Laba bersih Januari adalah Rp16.940.000."
    score_bad = evaluate_answer_relevancy(
        scenario.question, ans_bad, scenario, {}, llm=None
    )
    assert score_bad.score < 0.6
