"""Phase 7 tests: HTTP contract for /chat, /welcome, and /health."""
from __future__ import annotations

import logging
from dataclasses import dataclass

import pytest
from fastapi.testclient import TestClient

from app import chat_service, main
from app.chat_service import ChatOutcome
from app.config import settings
from app.generation.generator import GenerationResult
from app.guardrails import Intent
from app.schemas import ChatResponse
from app.templates import DISCLAIMER

client = TestClient(main.app)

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


def test_health_reports_collection_and_manifest(monkeypatch) -> None:
    monkeypatch.setattr(main, "_collection_count", lambda: 115)
    monkeypatch.setattr(
        main,
        "_manifest_info",
        lambda: {
            "fetched_at": "2026-12-06T18:26:37+00:00",
            "generated_at": "2026-12-06T23:56:37+00:00",
        },
    )

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "collection_ready": True,
        "corpus_count": 5,
        "collection_count": 115,
        "fetched_at": "2026-12-06T18:26:37+00:00",
        "manifest_generated_at": "2026-12-06T23:56:37+00:00",
    }


def test_health_reports_empty_store(monkeypatch) -> None:
    monkeypatch.setattr(main, "_collection_count", lambda: 0)
    monkeypatch.setattr(main, "_manifest_info", lambda: {})

    data = client.get("/health").json()

    assert data["collection_ready"] is False
    assert data["collection_count"] == 0
    assert data["fetched_at"] is None
    assert data["manifest_generated_at"] is None


def test_welcome_has_line_examples_and_disclaimer() -> None:
    response = client.get("/welcome")

    assert response.status_code == 200
    data = response.json()
    assert data["welcome"]
    assert len(data["examples"]) == 3
    assert data["disclaimer"] == DISCLAIMER


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"message": ""},
        {"message": "   "},
        {"message": "x" * 1001},
    ],
)
def test_chat_rejects_invalid_requests(payload: dict) -> None:
    assert client.post("/chat", json=payload).status_code == 422


@pytest.mark.parametrize(
    ("message", "expected_type"),
    [
        ("Should I buy HDFC Flexi Cap?", "refusal"),
        ("What returns will I get?", "performance"),
        ("My PAN is ABCDE1234F", "pii_block"),
        ("What is the expense ratio of SBI Bluechip Fund?", "out_of_scope"),
        ("hi", "greeting"),
    ],
)
def test_chat_routes_guardrail_intents(message: str, expected_type: str) -> None:
    response = client.post("/chat", json={"message": message})

    assert response.status_code == 200
    data = response.json()
    assert data["type"] == expected_type
    assert data["answer"]
    assert data["disclaimer"] == DISCLAIMER


def test_chat_returns_fact_with_citation_and_date(monkeypatch) -> None:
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

    response = client.post(
        "/chat",
        json={"message": "What is the expense ratio of HDFC Large Cap Fund?"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["type"] == "fact"
    assert data["answer"] == "Expense ratio is 1.0%."
    assert data["citation"] == {
        "title": "HDFC Large Cap Fund Direct Growth",
        "url": URL,
    }
    assert data["last_updated_from_sources"] == "2026-12-06"
    assert data["disclaimer"] == DISCLAIMER


def test_chat_does_not_log_message_body(monkeypatch, caplog) -> None:
    monkeypatch.setattr(
        main,
        "answer_message",
        lambda _message: ChatOutcome(
            response=ChatResponse(
                answer="Refused.",
                citation=None,
                last_updated_from_sources=None,
                type="refusal",
                disclaimer=DISCLAIMER,
            ),
            intent=Intent.REFUSAL,
            latency_ms=1.0,
        ),
    )
    secret = "My PAN is ABCDE1234F"

    with caplog.at_level(logging.INFO, logger="app.main"):
        response = client.post("/chat", json={"message": secret})

    assert response.status_code == 200
    assert secret not in caplog.text
    assert "ABCDE1234F" not in caplog.text
    assert "intent=refusal" in caplog.text
    assert "type=refusal" in caplog.text


def test_cors_allows_frontend_origin() -> None:
    response = client.options(
        "/chat",
        headers={
            "Origin": settings.frontend_origin,
            "Access-Control-Request-Method": "POST",
        },
    )

    assert response.headers.get("access-control-allow-origin") == settings.frontend_origin
