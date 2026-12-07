"""Phase 5 tests: fixed prompt templates and context injection."""
from __future__ import annotations

from dataclasses import dataclass

from app.generation import prompts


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
            "source_url": "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
            "fetched_at": "2026-12-06T18:26:32+00:00",
            "page_title": "HDFC Large Cap Fund Direct Growth",
        },
    )
]


def test_system_prompt_has_hard_rules() -> None:
    prompt = prompts.SYSTEM_PROMPT.lower()
    assert "three sentences" in prompt
    assert "exactly one source url" in prompt
    assert "never give investment advice" in prompt
    assert "approved sources" in prompt
    assert "last updated from sources" in prompt


def test_format_context_includes_metadata_and_text() -> None:
    context = prompts.format_context(CHUNKS)
    assert "[Source 1]" in context
    assert "Scheme: HDFC Large Cap Fund Direct Growth" in context
    assert "Section: Expense ratio" in context
    assert "URL: https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth" in context
    assert "Fetched at: 2026-12-06T18:26:32+00:00" in context
    assert "Expense ratio: 1.0%" in context


def test_build_user_prompt_injects_question_context_and_date() -> None:
    prompt = prompts.build_user_prompt(
        "What is the expense ratio of HDFC Large Cap Fund?",
        CHUNKS,
        "2026-12-06",
    )
    assert "Question: What is the expense ratio of HDFC Large Cap Fund?" in prompt
    assert "Expense ratio: 1.0%" in prompt
    assert "Last updated from sources: 2026-12-06" in prompt
    assert "use only this" in prompt.lower()


def test_format_context_handles_missing_metadata() -> None:
    context = prompts.format_context([FakeChunk("bare text", {})])
    assert "Scheme: unknown" in context
    assert "bare text" in context
