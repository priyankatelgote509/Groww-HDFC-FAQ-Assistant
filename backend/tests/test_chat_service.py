"""Phase 7 tests: chat orchestration and privacy-safe telemetry."""
from __future__ import annotations

import logging
from dataclasses import dataclass

import pytest

from app import chat_service
from app.chat_service import answer_message
from app.generation.generator import GenerationResult
from app.guardrails import Intent
from app.templates import EDUCATION_URL, ERROR_ANSWER, NOT_FOUND_ANSWER

URL = "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth"


@dataclass
class FakeChunk:
    text: str
    metadata: dict
    score: float = 0.9
    low_confidence: bool = False


CHUNKS = [
    FakeChunk(
        "HDFC Large Cap Fund Direct Growth › Expense ratio\nExpense ratio: 1.0%",
        {
            "scheme": "HDFC Large Cap Fund Direct Growth",
            "section": "Expense ratio",
            "source_url": URL,
            "page_title": "HDFC Large Cap Fund Direct Growth",
            "fetched_at": "2026-12-06T18:26:32+00:00",
        },
    )
]


def test_non_fact_intent_skips_retrieval(monkeypatch) -> None:
    def boom(_message):
        raise AssertionError("retrieval must not run for guardrail intents")

    monkeypatch.setattr(chat_service, "retrieve", boom)

    outcome = answer_message("Should I buy HDFC Flexi Cap?")

    assert outcome.intent is Intent.REFUSAL
    assert outcome.response.type == "refusal"
    assert outcome.response.citation is not None
    assert outcome.response.citation.url == EDUCATION_URL
    assert outcome.top_score is None


def test_fact_runs_retrieval_and_generation(monkeypatch) -> None:
    monkeypatch.setattr(chat_service, "retrieve", lambda _message: CHUNKS)
    monkeypatch.setattr(
        chat_service,
        "generate_answer",
        lambda _message, _chunks: GenerationResult(
            answer="Expense ratio is 1.0%.",
            source_url=URL,
            source_title="HDFC Large Cap Fund Direct Growth",
            used_fallback=False,
        ),
    )

    outcome = answer_message("What is the expense ratio of HDFC Large Cap Fund?")

    assert outcome.intent is Intent.FACT
    assert outcome.response.type == "fact"
    assert outcome.response.answer == "Expense ratio is 1.0%."
    assert outcome.response.citation is not None
    assert outcome.response.citation.url == URL
    assert outcome.top_score == pytest.approx(0.9)
    assert outcome.used_fallback is False
    assert outcome.latency_ms >= 0


def test_low_confidence_returns_out_of_scope(monkeypatch) -> None:
    low = [FakeChunk(CHUNKS[0].text, CHUNKS[0].metadata, score=0.1, low_confidence=True)]
    monkeypatch.setattr(chat_service, "retrieve", lambda _message: low)

    def boom(_message, _chunks):
        raise AssertionError("generation must not run on low confidence")

    monkeypatch.setattr(chat_service, "generate_answer", boom)

    outcome = answer_message("What is the weather in Mumbai?")

    assert outcome.response.type == "out_of_scope"
    assert outcome.response.answer == NOT_FOUND_ANSWER
    assert outcome.response.citation is None


def test_no_chunks_returns_out_of_scope(monkeypatch) -> None:
    monkeypatch.setattr(chat_service, "retrieve", lambda _message: [])

    outcome = answer_message("What is the expense ratio of HDFC Large Cap Fund?")

    assert outcome.response.type == "out_of_scope"
    assert outcome.response.answer == NOT_FOUND_ANSWER


def test_statement_query_without_context_is_not_found(monkeypatch) -> None:
    monkeypatch.setattr(chat_service, "retrieve", lambda _message: CHUNKS)

    def boom(_message, _chunks):
        raise AssertionError("generation must not run without statement context")

    monkeypatch.setattr(chat_service, "generate_answer", boom)

    outcome = answer_message("How do I download my capital-gains statement?")

    assert outcome.response.type == "out_of_scope"
    assert outcome.response.answer == NOT_FOUND_ANSWER


def test_incidental_glossary_mention_is_not_statement_context(monkeypatch) -> None:
    """A lower-ranked 'capital gains' glossary hit must not ground an answer."""
    top = FakeChunk(
        "HDFC ELSS Tax Saver Fund Direct Plan Growth › Investment Objective\n"
        "The scheme seeks to generate capital appreciation from equity "
        "instruments. Scheme Information Document(SID)",
        {
            "scheme": "HDFC ELSS Tax Saver Fund Direct Plan Growth",
            "section": "Investment Objective",
            "source_url": (
                "https://groww.in/mutual-funds/"
                "hdfc-elss-tax-saver-fund-direct-plan-growth"
            ),
        },
    )
    glossary = FakeChunk(
        "HDFC ELSS Tax Saver Fund Direct Plan Growth › Understand terms\n"
        "A percentage of your capital gains is taxed as per your slab.",
        {
            "scheme": "HDFC ELSS Tax Saver Fund Direct Plan Growth",
            "section": "Understand terms",
            "source_url": (
                "https://groww.in/mutual-funds/"
                "hdfc-elss-tax-saver-fund-direct-plan-growth"
            ),
        },
        score=0.35,
    )
    monkeypatch.setattr(chat_service, "retrieve", lambda _message: [top, glossary])

    def boom(_message, _chunks):
        raise AssertionError("generation must not run for the statement gap")

    monkeypatch.setattr(chat_service, "generate_answer", boom)

    outcome = answer_message("How do I download my capital-gains statement?")

    assert outcome.response.type == "out_of_scope"
    assert outcome.response.citation is None


def test_statement_query_with_context_generates(monkeypatch) -> None:
    statement_chunks = [
        FakeChunk(
            "HDFC Mutual Fund › Statements\nDownload your capital gains statement here.",
            CHUNKS[0].metadata,
        )
    ]
    monkeypatch.setattr(chat_service, "retrieve", lambda _message: statement_chunks)
    monkeypatch.setattr(
        chat_service,
        "generate_answer",
        lambda _message, _chunks: GenerationResult(
            answer="You can download the capital gains statement from the source page.",
            source_url=URL,
            used_fallback=False,
        ),
    )

    outcome = answer_message("How do I download my capital-gains statement?")

    assert outcome.response.type == "fact"


def test_pipeline_error_returns_error_response(monkeypatch) -> None:
    def boom(_message):
        raise RuntimeError("embedding failed")

    monkeypatch.setattr(chat_service, "retrieve", boom)

    outcome = answer_message("What is the expense ratio of HDFC Large Cap Fund?")

    assert outcome.response.type == "error"
    assert outcome.response.answer == ERROR_ANSWER
    assert outcome.response.citation is None


def test_message_body_is_never_logged(monkeypatch, caplog) -> None:
    monkeypatch.setattr(chat_service, "retrieve", lambda _message: CHUNKS)
    monkeypatch.setattr(
        chat_service,
        "generate_answer",
        lambda _message, _chunks: GenerationResult(answer="Fact.", source_url=URL),
    )
    secret = "What is the expense ratio of HDFC Large Cap Fund?"

    with caplog.at_level(logging.DEBUG, logger="app.chat_service"):
        answer_message(secret)

    assert secret not in caplog.text
    assert "HDFC Large Cap" not in caplog.text


def test_error_log_contains_only_exception_type(monkeypatch, caplog) -> None:
    def boom(_message):
        raise RuntimeError("sensitive detail")

    monkeypatch.setattr(chat_service, "retrieve", boom)

    with caplog.at_level(logging.ERROR, logger="app.chat_service"):
        answer_message("my secret question")

    assert "RuntimeError" in caplog.text
    assert "sensitive detail" not in caplog.text
    assert "secret question" not in caplog.text
