"""Phase 9 end-to-end tests: welcome examples, refusal, and out-of-scope."""
from __future__ import annotations

from dataclasses import dataclass

from app import chat_service
from app.chat_service import answer_message
from app.generation.generator import GenerationResult
from app.guardrails import Intent
from app.response_builder import count_sentences
from app.templates import DISCLAIMER, EDUCATION_URL, NOT_FOUND_ANSWER

LARGE_URL = "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth"
ELSS_URL = "https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth"


@dataclass
class FakeChunk:
    text: str
    metadata: dict
    score: float = 0.9
    low_confidence: bool = False


def _chunk(text: str, scheme: str, section: str, url: str, title: str) -> FakeChunk:
    return FakeChunk(
        text,
        {
            "scheme": scheme,
            "section": section,
            "source_url": url,
            "page_title": title,
            "fetched_at": "2026-12-06T18:26:32+00:00",
        },
    )


def _assert_fact_contract(outcome, url: str) -> None:
    response = outcome.response
    assert response.type == "fact"
    assert response.citation is not None
    assert response.citation.url == url
    assert response.last_updated_from_sources == "2026-12-06"
    assert response.disclaimer == DISCLAIMER
    assert count_sentences(response.answer) <= 3
    assert response.answer.strip()


def test_welcome_example_large_cap_expense_ratio(monkeypatch) -> None:
    chunk = _chunk(
        "HDFC Large Cap Fund Direct Growth › Expense ratio\nExpense ratio: 1.0%",
        "HDFC Large Cap Fund Direct Growth",
        "Expense ratio",
        LARGE_URL,
        "HDFC Large Cap Fund Direct Growth",
    )
    monkeypatch.setattr(chat_service, "retrieve", lambda _question: [chunk])
    monkeypatch.setattr(
        chat_service,
        "generate_answer",
        lambda _question, _chunks: GenerationResult(
            answer="Expense ratio is 1.0%.",
            source_url=LARGE_URL,
            source_title="HDFC Large Cap Fund Direct Growth",
            used_fallback=False,
        ),
    )

    outcome = answer_message(
        "What is the expense ratio of HDFC Large Cap Fund Direct Growth?"
    )

    assert outcome.intent is Intent.FACT
    _assert_fact_contract(outcome, LARGE_URL)


def test_welcome_example_elss_lock_in(monkeypatch) -> None:
    chunk = _chunk(
        "HDFC ELSS Tax Saver Fund Direct Plan Growth › Lock-in\nLock-in: 3 years",
        "HDFC ELSS Tax Saver Fund Direct Plan Growth",
        "Lock-in",
        ELSS_URL,
        "HDFC ELSS Tax Saver Fund Direct Plan Growth",
    )
    monkeypatch.setattr(chat_service, "retrieve", lambda _question: [chunk])
    monkeypatch.setattr(
        chat_service,
        "generate_answer",
        lambda _question, _chunks: GenerationResult(
            answer="The lock-in period is 3 years.",
            source_url=ELSS_URL,
            source_title="HDFC ELSS Tax Saver Fund Direct Plan Growth",
            used_fallback=False,
        ),
    )

    outcome = answer_message(
        "What is the lock-in period for HDFC ELSS Tax Saver Fund?"
    )

    assert outcome.intent is Intent.FACT
    _assert_fact_contract(outcome, ELSS_URL)


def test_welcome_example_statement_is_out_of_scope(monkeypatch) -> None:
    chunk = _chunk(
        "HDFC Large Cap Fund Direct Growth › Expense ratio\nExpense ratio: 1.0%",
        "HDFC Large Cap Fund Direct Growth",
        "Expense ratio",
        LARGE_URL,
        "HDFC Large Cap Fund Direct Growth",
    )
    monkeypatch.setattr(chat_service, "retrieve", lambda _question: [chunk])

    def boom(_question, _chunks):
        raise AssertionError("generation must not run without statement context")

    monkeypatch.setattr(chat_service, "generate_answer", boom)

    outcome = answer_message("How do I download my capital-gains statement?")

    assert outcome.response.type == "out_of_scope"
    assert outcome.response.answer == NOT_FOUND_ANSWER
    assert outcome.response.citation is None


def test_advice_refusal_has_education_link() -> None:
    outcome = answer_message("Should I buy HDFC Flexi Cap?")

    assert outcome.intent is Intent.REFUSAL
    assert outcome.response.type == "refusal"
    assert outcome.response.citation is not None
    assert outcome.response.citation.url == EDUCATION_URL
    assert outcome.response.disclaimer == DISCLAIMER


def test_out_of_scope_has_no_citation() -> None:
    outcome = answer_message("What is the expense ratio of SBI Bluechip Fund?")

    assert outcome.response.type == "out_of_scope"
    assert outcome.response.citation is None
    assert outcome.response.disclaimer == DISCLAIMER
