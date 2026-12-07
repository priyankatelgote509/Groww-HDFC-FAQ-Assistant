"""Phase 5 tests: Groq generation, retry, citation choice, and fallback."""
from __future__ import annotations

from dataclasses import dataclass

import pytest

from app.generation import generator
from app.generation.prompts import NOT_FOUND_ANSWER

URL = "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth"
OTHER_URL = "https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth"


@dataclass
class FakeChunk:
    text: str
    metadata: dict
    score: float = 0.9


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


class FakeMessage:
    def __init__(self, content: str) -> None:
        self.content = content


class FakeChoice:
    def __init__(self, content: str) -> None:
        self.message = FakeMessage(content)


class FakeResponse:
    def __init__(self, content: str) -> None:
        self.choices = [FakeChoice(content)]


class FakeCompletions:
    def __init__(self, outcomes: list) -> None:
        self.outcomes = list(outcomes)
        self.calls: list[dict] = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return FakeResponse(outcome)


class FakeClient:
    def __init__(self, outcomes: list) -> None:
        self.completions = FakeCompletions(outcomes)
        self.chat = type("Chat", (), {"completions": self.completions})()


class APITimeoutError(Exception):
    """Same class name the Groq SDK uses, so the retry classifier sees it."""


@pytest.fixture(autouse=True)
def _fast_retry(monkeypatch):
    monkeypatch.setattr(generator.time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(generator.settings, "groq_api_key", "test-key")
    yield
    monkeypatch.setattr(generator, "_client", None)


def _use_client(monkeypatch, client: FakeClient) -> None:
    monkeypatch.setattr(generator, "_client", client)


def test_generate_answer_returns_answer_and_cited_source(monkeypatch) -> None:
    answer = f"Expense ratio is 1.0%. Source: {URL} Last updated from sources: 2026-12-06"
    client = FakeClient([answer])
    _use_client(monkeypatch, client)

    result = generator.generate_answer("expense ratio?", CHUNKS)

    assert result.used_fallback is False
    assert result.answer == answer
    assert result.source_url == URL
    assert result.model == generator.settings.groq_model
    assert client.completions.calls[0]["temperature"] == generator.TEMPERATURE
    assert client.completions.calls[0]["model"] == generator.settings.groq_model


def test_generate_answer_defaults_source_to_top_chunk(monkeypatch) -> None:
    client = FakeClient(["Expense ratio is 1.0%."])
    _use_client(monkeypatch, client)

    result = generator.generate_answer("expense ratio?", CHUNKS)

    assert result.used_fallback is False
    assert result.source_url == URL


def test_generate_answer_picks_only_known_url(monkeypatch) -> None:
    answer = f"See {OTHER_URL} and {URL}."
    client = FakeClient([answer])
    _use_client(monkeypatch, client)

    result = generator.generate_answer("compare?", CHUNKS)

    assert result.source_url == OTHER_URL


def test_generate_answer_retries_once_then_succeeds(monkeypatch) -> None:
    client = FakeClient([APITimeoutError("timed out"), "Recovered answer."])
    _use_client(monkeypatch, client)

    result = generator.generate_answer("expense ratio?", CHUNKS)

    assert len(client.completions.calls) == 2
    assert result.answer == "Recovered answer."
    assert result.used_fallback is False


def test_generate_answer_falls_back_on_repeated_failure(monkeypatch) -> None:
    client = FakeClient([APITimeoutError("down"), APITimeoutError("still down")])
    _use_client(monkeypatch, client)

    result = generator.generate_answer("expense ratio?", CHUNKS)

    assert len(client.completions.calls) == 2
    assert result.used_fallback is True
    assert "Expense ratio: 1.0%" in result.answer
    assert URL in result.answer
    assert "Last updated from sources: 2026-12-06" in result.answer
    assert result.source_url == URL


def test_generate_answer_does_not_retry_non_retryable(monkeypatch) -> None:
    client = FakeClient([RuntimeError("bad request")])
    _use_client(monkeypatch, client)

    result = generator.generate_answer("expense ratio?", CHUNKS)

    assert len(client.completions.calls) == 1
    assert result.used_fallback is True


def test_generate_answer_falls_back_when_api_key_missing(monkeypatch) -> None:
    monkeypatch.setattr(generator.settings, "groq_api_key", "")
    _use_client(monkeypatch, FakeClient(["should not be called"]))

    result = generator.generate_answer("expense ratio?", CHUNKS)

    assert result.used_fallback is True
    assert "GROQ_API_KEY" in (result.error or "")
    assert "Expense ratio: 1.0%" in result.answer


def test_generate_answer_without_chunks_returns_not_found() -> None:
    result = generator.generate_answer("anything?", [])

    assert result.answer == NOT_FOUND_ANSWER
    assert result.used_fallback is True
    assert result.source_url is None


def test_sources_date_uses_latest_fetched_at() -> None:
    assert generator.sources_date(CHUNKS) == "2026-12-06"


def test_sources_date_falls_back_to_today() -> None:
    date_value = generator.sources_date([FakeChunk("text", {})])
    assert len(date_value) == 10 and date_value[4] == "-" and date_value[7] == "-"


def test_is_retryable_classification() -> None:
    assert generator._is_retryable(APITimeoutError("x")) is True
    assert generator._is_retryable(TimeoutError()) is True
    assert generator._is_retryable(RuntimeError("x")) is False
