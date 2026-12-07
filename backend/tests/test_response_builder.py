"""Phase 6 tests: post-generation response contract enforcement."""
from __future__ import annotations

from dataclasses import dataclass

import pytest

from app import response_builder as rb
from app.guardrails import Intent
from app.templates import (
    DISCLAIMER,
    EDUCATION_URL,
    FACTSHEET_URL,
    NOT_FOUND_ANSWER,
)

URL = "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth"
OTHER_URL = "https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth"
UNKNOWN_URL = "https://example.com/not-approved"


@dataclass
class FakeChunk:
    text: str
    metadata: dict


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
    ),
    FakeChunk(
        "HDFC Mid Cap Fund Direct Growth › Expense ratio\nExpense ratio: 0.73%",
        {
            "scheme": "HDFC Mid Cap Fund Direct Growth",
            "section": "Expense ratio",
            "source_url": OTHER_URL,
            "page_title": "HDFC Mid Cap Fund Direct Growth",
            "fetched_at": "2026-12-05T10:00:00+00:00",
        },
    ),
]


def _sentences(text: str) -> list[str]:
    return rb._split_sentences(text)


def test_fact_response_has_one_citation_date_and_disclaimer() -> None:
    raw = f"Expense ratio is 1.0%. Source: {URL} Last updated from sources: 2026-12-06"

    response = rb.build_response(raw, CHUNKS)

    assert response.type == "fact"
    assert response.answer == "Expense ratio is 1.0%."
    assert response.citation is not None
    assert response.citation.url == URL
    assert response.citation.title == "HDFC Large Cap Fund Direct Growth"
    assert response.last_updated_from_sources == "2026-12-06"
    assert response.disclaimer == DISCLAIMER


def test_fact_answer_is_trimmed_to_three_sentences() -> None:
    raw = "One. Two. Three. Four. Five."

    response = rb.build_response(raw, CHUNKS)

    assert response.answer == "One. Two. Three."
    assert len(_sentences(response.answer)) == 3


def test_fact_uses_top_chunk_when_answer_has_no_url() -> None:
    response = rb.build_response("Expense ratio is 1.0%.", CHUNKS)

    assert response.citation is not None
    assert response.citation.url == URL


def test_fact_ignores_unknown_url_and_uses_approved_one() -> None:
    raw = f"See {UNKNOWN_URL} for more."

    response = rb.build_response(raw, CHUNKS)

    assert response.citation is not None
    assert response.citation.url == URL
    assert UNKNOWN_URL not in response.answer


def test_fact_prefers_generator_source_url() -> None:
    response = rb.build_response(
        "Expense ratio is 0.73%.",
        CHUNKS,
        source_url=OTHER_URL,
        source_title="HDFC Mid Cap Fund Direct Growth",
    )

    assert response.citation is not None
    assert response.citation.url == OTHER_URL


def test_empty_answer_falls_back_to_top_chunk() -> None:
    response = rb.build_response("", CHUNKS)

    assert response.type == "fact"
    assert response.answer == "Expense ratio: 1.0%"
    assert response.citation is not None
    assert response.citation.url == URL


def test_fact_without_approved_source_becomes_out_of_scope() -> None:
    chunk = FakeChunk("fact", {"source_url": UNKNOWN_URL, "page_title": "x"})

    response = rb.build_response("Some answer.", [chunk])

    assert response.type == "out_of_scope"
    assert response.answer == NOT_FOUND_ANSWER
    assert response.citation is None


def test_fact_without_chunks_and_answer_becomes_out_of_scope() -> None:
    response = rb.build_response("", [])

    assert response.type == "out_of_scope"
    assert response.citation is None
    assert response.last_updated_from_sources is None


@pytest.mark.parametrize(
    ("intent", "expected_type", "expected_url"),
    [
        (Intent.REFUSAL, "refusal", EDUCATION_URL),
        (Intent.PERFORMANCE, "performance", FACTSHEET_URL),
        (Intent.PII_BLOCK, "pii_block", None),
        (Intent.OUT_OF_SCOPE, "out_of_scope", None),
        (Intent.GREETING, "greeting", None),
    ],
)
def test_intent_responses_have_expected_shape(
    intent: Intent, expected_type: str, expected_url: str | None
) -> None:
    response = rb.build_intent_response(intent)

    assert response.type == expected_type
    assert response.disclaimer == DISCLAIMER
    assert len(_sentences(response.answer)) <= 3
    if expected_url is None:
        assert response.citation is None
    else:
        assert response.citation is not None
        assert response.citation.url == expected_url


def test_refusal_does_not_recommend() -> None:
    response = rb.build_intent_response(Intent.REFUSAL)

    assert "can't give investment advice" in response.answer
    assert "should buy" not in response.answer.lower()


def test_build_intent_response_rejects_fact() -> None:
    with pytest.raises(ValueError):
        rb.build_intent_response(Intent.FACT)


def test_sentence_splitter_keeps_decimals_and_abbreviations() -> None:
    sentences = rb._split_sentences("The exit load is 1.0% for Rs. 100 units. It applies within 1 year.")
    assert len(sentences) == 2
    assert "Rs. 100" in sentences[0]


def test_unknown_response_type_defaults_to_fact() -> None:
    response = rb.build_response("Expense ratio is 1.0%.", CHUNKS, response_type="bogus")
    assert response.type == "fact"
