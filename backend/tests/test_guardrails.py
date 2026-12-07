"""Phase 6 tests: pre-retrieval intent classification."""
from __future__ import annotations

import pytest

from app.guardrails import Intent, classify


@pytest.mark.parametrize(
    "message",
    [
        "Should I buy HDFC Flexi Cap?",
        "Is HDFC Large Cap a good fund?",
        "Which fund should I invest in?",
        "Will HDFC Mid Cap go up?",
        "Can you recommend a fund for me?",
        "Is it safe to invest in this scheme?",
    ],
)
def test_advice_is_refused(message: str) -> None:
    assert classify(message) is Intent.REFUSAL


@pytest.mark.parametrize(
    "message",
    [
        "What returns will I get?",
        "What is the CAGR of HDFC ELSS?",
        "Compare returns of these funds",
        "How much will I earn from HDFC Mid Cap?",
        "What was the 3-year return?",
    ],
)
def test_performance_questions(message: str) -> None:
    assert classify(message) is Intent.PERFORMANCE


@pytest.mark.parametrize(
    "message",
    [
        "My PAN is ABCDE1234F",
        "Aadhaar 1234 5678 9012",
        "Call me on 9876543210",
        "Email me at user@example.com",
        "My OTP is 123456",
        "Here is my account number 12345678",
        "bank account details",
    ],
)
def test_pii_is_blocked(message: str) -> None:
    assert classify(message) is Intent.PII_BLOCK


@pytest.mark.parametrize(
    "message",
    [
        "What is the expense ratio of SBI Bluechip Fund?",
        "Tell me about Axis Mutual Fund",
        "HDFC Small Cap Fund expense ratio",
        "Compare HDFC Large Cap with Kotak Emerging Equity",
    ],
)
def test_out_of_scope_entities(message: str) -> None:
    assert classify(message) is Intent.OUT_OF_SCOPE


@pytest.mark.parametrize(
    "message",
    ["", "hi", "Hello!", "What can you do?", "who are you", "help", "show me examples"],
)
def test_greeting_and_meta(message: str) -> None:
    assert classify(message) is Intent.GREETING


@pytest.mark.parametrize(
    "message",
    [
        "What is the expense ratio of HDFC Large Cap Fund Direct Growth?",
        "Exit load for HDFC Flexi Cap?",
        "Lock-in period for HDFC ELSS Tax Saver Fund?",
        "Minimum SIP for HDFC Mid Cap Fund?",
        "What is the riskometer of HDFC Large Cap Fund?",
        "What is the benchmark of HDFC ELSS?",
        "What is the total return index used as benchmark?",
        "What is the expense ratio?",
        "What is the AUM of HDFC Mutual Fund?",
        "How old is HDFC AMC?",
    ],
)
def test_factual_questions_are_facts(message: str) -> None:
    assert classify(message) is Intent.FACT


def test_benchmark_name_is_not_performance() -> None:
    assert classify("Which total return index is the benchmark for HDFC ELSS?") is Intent.FACT
