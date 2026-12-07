"""Phase 2 tests: heading-aware chunking, metadata, overlap, determinism."""
from __future__ import annotations

import re

from app.pipeline.chunker import (
    MAX_TOKENS,
    OVERLAP_WORDS,
    TARGET_WORDS,
    chunk_document,
    chunk_documents,
    estimate_tokens,
    split_text,
)
from app.pipeline.loader import Document, Section

URL = "https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth"

DOC = Document(
    url=URL,
    title="HDFC ELSS Tax Saver Fund Direct Plan Growth - NAV, Mutual Fund Performance & Portfolio",
    fetched_at="2026-12-06T10:00:00+00:00",
    text="Key facts\nScheme: HDFC ELSS Tax Saver Fund Direct Plan Growth\nLock-in: 3 years",
    scheme="HDFC ELSS Tax Saver Fund",
    sections=[
        Section(
            heading="Key facts",
            level=1,
            text="Scheme: HDFC ELSS Tax Saver Fund Direct Plan Growth\n"
            "Expense ratio: 1.18%\nExit load: Nil\nLock-in: 3 years",
        ),
        Section(
            heading="Lock-in",
            level=3,
            text="The lock-in period for ELSS funds is three years from the date of investment.",
        ),
    ],
)

REQUIRED_METADATA = {
    "chunk_id",
    "source_url",
    "page_title",
    "scheme",
    "section",
    "fetched_at",
}


def test_chunk_metadata_is_complete() -> None:
    chunks = chunk_document(DOC)
    assert chunks
    for chunk in chunks:
        for key in REQUIRED_METADATA:
            assert chunk.metadata.get(key), f"missing {key}"
        assert chunk.metadata["source_url"] == URL
        assert chunk.metadata["fetched_at"] == DOC.fetched_at


def test_context_header_is_prepended() -> None:
    chunks = chunk_document(DOC)
    lock_in_chunk = next(c for c in chunks if c.metadata["section"] == "Lock-in")
    assert lock_in_chunk.text.startswith("HDFC ELSS Tax Saver Fund Direct Plan Growth › Lock-in")


def test_key_facts_split_into_per_fact_chunks() -> None:
    chunks = chunk_document(DOC)
    sections = {c.metadata["section"] for c in chunks}
    assert {"Scheme", "Expense ratio", "Exit load", "Lock-in"}.issubset(sections)

    expense = next(c for c in chunks if c.metadata["section"] == "Expense ratio")
    assert expense.text.startswith("HDFC ELSS Tax Saver Fund Direct Plan Growth › Expense ratio")
    assert "Expense ratio: 1.18%" in expense.text

    lock_in = next(c for c in chunks if c.metadata["section"] == "Lock-in")
    assert "Lock-in: 3 years" in lock_in.text


def test_chunk_ids_are_deterministic() -> None:
    first = [c.chunk_id for c in chunk_document(DOC)]
    second = [c.chunk_id for c in chunk_document(DOC)]
    assert first == second


def test_fallback_when_document_has_no_sections() -> None:
    document = Document(
        url=URL,
        title="HDFC ELSS Tax Saver Fund Direct Plan Growth",
        fetched_at="2026-12-06T10:00:00+00:00",
        text="Expense ratio: 1.18%. Exit load: Nil.",
        scheme="HDFC ELSS Tax Saver Fund",
    )
    chunks = chunk_document(document)
    assert len(chunks) == 1
    assert chunks[0].metadata["section"] == "Overview"
    assert "Expense ratio: 1.18%" in chunks[0].text


def test_long_section_splits_with_overlap() -> None:
    sentences = [
        f"Sentence {i} explains a distinct mutual fund fact about the scheme." for i in range(40)
    ]
    text = " ".join(sentences)

    chunks = split_text(text, target_words=60, overlap_words=15)

    assert len(chunks) > 1
    first_sentences = re.split(r"(?<=[.!?])\s+", chunks[0])
    last_sentence = first_sentences[-1]
    assert last_sentence in chunks[1]


def test_chunks_respect_token_budget_for_normal_text() -> None:
    sentences = [f"Fact number {i} is a plain sentence about the fund." for i in range(120)]
    chunks = split_text(" ".join(sentences))
    for chunk in chunks:
        # One sentence may push a chunk slightly over; allow a small margin.
        assert estimate_tokens(chunk) <= MAX_TOKENS + 40
    assert TARGET_WORDS < MAX_TOKENS


def test_chunk_documents_concatenates() -> None:
    second = Document(
        url="https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
        title="HDFC Large Cap Fund Direct Growth",
        fetched_at=DOC.fetched_at,
        text="Expense ratio: 1.0%",
        scheme="HDFC Large Cap Fund",
        sections=[Section("Key facts", 1, "Scheme: HDFC Large Cap Fund Direct Growth\nExpense ratio: 1.0%")],
    )
    chunks = chunk_documents([DOC, second])
    urls = {c.metadata["source_url"] for c in chunks}
    assert urls == {DOC.url, second.url}
    assert OVERLAP_WORDS > 0


def test_performance_sections_are_excluded() -> None:
    document = Document(
        url=URL,
        title="HDFC ELSS Tax Saver Fund Direct Plan Growth",
        fetched_at=DOC.fetched_at,
        text="",
        scheme="HDFC ELSS Tax Saver Fund",
        sections=[
            Section("Key facts", 1, "Scheme: HDFC ELSS Tax Saver Fund Direct Plan Growth\nExpense ratio: 1.18%"),
            Section("Return calculator", 3, "1 year +7.02% 3 years +11.03%"),
            Section("Returns and rankings", 3, "Fund ranked 1 of 10."),
        ],
    )
    chunks = chunk_document(document)
    sections = {c.metadata["section"] for c in chunks}
    assert "Return calculator" not in sections
    assert "Returns and rankings" not in sections
    assert "Expense ratio" in sections


def test_amc_page_skips_out_of_scope_scheme_sections() -> None:
    document = Document(
        url="https://groww.in/mutual-funds/amc/hdfc-mutual-funds",
        title="HDFC Mutual Fund",
        fetched_at=DOC.fetched_at,
        text="",
        scheme="HDFC Mutual Fund",
        sections=[
            Section("HDFC Medium to Long Term Fund Direct Growth", 3, "A debt scheme with a medium duration profile."),
            Section("HDFC ELSS Tax Saver Fund Direct Plan Growth", 3, "An ELSS scheme with a three year lock-in period."),
        ],
    )
    chunks = chunk_document(document)
    headings = {c.metadata["section"] for c in chunks}
    assert "HDFC Medium to Long Term Fund Direct Growth" not in headings
    assert "HDFC ELSS Tax Saver Fund Direct Plan Growth" in headings
