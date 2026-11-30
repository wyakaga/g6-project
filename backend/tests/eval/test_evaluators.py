from __future__ import annotations

from app.eval.evaluators import (
    evaluate_answer_relevancy,
    evaluate_completeness,
    evaluate_faithfulness,
    evaluate_hallucination,
    evaluate_numbers,
    extract_claims,
    extract_numbers_from_text,
    sanitize_text_for_numbers,
    verify_claims_offline,
    verify_claims_with_judge,
    verify_claims_with_llm,
)
from app.eval.schemas import EvalScenario
from app.judgment.jev_client import Answer, Judgment, Question
from app.llm.client import LlmResult
import json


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


def test_extract_claims_deterministic_preserves_currency_decimals_and_strips_bibliography():
    answer = (
        "Halo rekan finance.\n"
        "Tercatat pengeluaran Rp175.000 pada tanggal 2026-01-18 untuk pembelian bensin operasional.\n"
        "Total saldo kas saat ini adalah Rp12.500.000.\n\n"
        "Sumber:\n"
        "[1] SOP Kas Operasional - Pengeluaran Bensin"
    )
    claims = extract_claims(answer, question="Berapa pengeluaran bensin?", llm=None)
    assert len(claims) == 2
    # Ensure currency with thousands dot was NOT split into "Rp175" and "000"
    assert any("Rp175.000" in c for c in claims)
    assert any("Rp12.500.000" in c for c in claims)
    # Ensure "Sumber:" bibliography was excluded from claims
    assert not any("Sumber:" in c for c in claims)
    assert not any("SOP Kas Operasional" in c for c in claims)
    # Ensure polite greeting "Halo..." was filtered out
    assert not any(c.lower().startswith("halo") for c in claims)


def test_extract_claims_with_llm():
    class MockLlm:
        model = "mock-llm"

        def complete(self, messages: list[dict], **kwargs) -> LlmResult:
            return LlmResult(
                text=json.dumps(
                    {
                        "claims": [
                            "Pengeluaran bensin Rp175.000",
                            "Tanggal 2026-01-18",
                        ]
                    }
                ),
                model=self.model,
            )

    claims = extract_claims("Jawaban mentah...", question="Pertanyaan?", llm=MockLlm())
    assert claims == ["Pengeluaran bensin Rp175.000", "Tanggal 2026-01-18"]


def test_verify_claims_with_judge():
    class MockJudge:
        model = "mock-judge"

        def judge(self, state: str, questions: list[Question], **kwargs) -> Judgment:
            q = questions[0]
            choice = "yes" if q.key == "claim_0" else "no"
            answers = {
                q.key: Answer(choice=choice, confidence=0.95),
            }
            return Judgment(answers=answers, model=self.model)

    claims = ["Biaya admin bank tercatat Rp25.000", "Ada biaya siluman Rp500.000"]
    context_str = "[1] SOP Rekonsiliasi: Biaya admin bank Rp25.000"
    results = verify_claims_with_judge(claims, context_str, MockJudge())
    assert len(results) == 2
    assert results[0][0] == claims[0]
    assert results[0][1] is True
    assert results[1][0] == claims[1]
    assert results[1][1] is False


def test_verify_claims_with_llm():
    class MockLlm:
        model = "mock-llm"

        def complete(self, messages: list[dict], **kwargs) -> LlmResult:
            body = {
                "verifications": [
                    {
                        "claim": "Klaim A",
                        "supported": True,
                        "reason": "Sesuai konteks SOP",
                    },
                    {
                        "claim": "Klaim B",
                        "supported": False,
                        "reason": "Tidak ada di dokumen",
                    },
                ]
            }
            return LlmResult(text=json.dumps(body), model=self.model)

    claims = ["Klaim A", "Klaim B"]
    results = verify_claims_with_llm(claims, "Konteks", MockLlm())
    assert len(results) == 2
    assert results[0][1] is True
    assert results[1][1] is False


def test_verify_claims_with_llm_fails_closed_on_error():
    class BrokenLlm:
        model = "broken-llm"

        def complete(self, messages: list[dict], **kwargs) -> LlmResult:
            raise RuntimeError("API down")

    results = verify_claims_with_llm(["Klaim A"], "Konteks", BrokenLlm())
    assert results == [("Klaim A", False, "llm_judge_unavailable")]


def test_evaluate_faithfulness_empty_claims():
    report = evaluate_faithfulness([])
    assert report.score == 1.0
    assert report.details.get("reason") == "no_claims_to_verify"


def test_evaluate_hallucination_zero_cases():
    report = evaluate_hallucination([], [], [])
    assert report.score == 0.0
