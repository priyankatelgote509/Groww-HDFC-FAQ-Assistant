"""Phase 0 smoke tests: app boots and the corpus registry is correct."""
from __future__ import annotations

import logging

from fastapi.testclient import TestClient

from app.config import CORPUS, CORPUS_URLS
from app.main import app

client = TestClient(app)

EXPECTED_URLS = {
    "https://groww.in/mutual-funds/amc/hdfc-mutual-funds",
    "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
    "https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth",
    "https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth",
    "https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth",
}


def test_health_ok() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["corpus_count"] == 5
    assert isinstance(body["collection_ready"], bool)


def test_root_banner() -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["health"] == "/health"


def test_corpus_has_exactly_five_pages() -> None:
    assert len(CORPUS) == 5
    assert set(CORPUS_URLS) == EXPECTED_URLS


def test_corpus_urls_are_approved_domain() -> None:
    assert all(url.startswith("https://groww.in/mutual-funds/") for url in CORPUS_URLS)


def test_warmup_swallows_errors(monkeypatch, caplog) -> None:
    """A failed warm-up is logged and never crashes startup."""
    from app import main
    from app.pipeline import embedder

    calls = []

    def boom(_text):
        calls.append(_text)
        raise RuntimeError("boom")

    monkeypatch.setattr(embedder, "embed_query", boom)
    monkeypatch.setattr("time.sleep", lambda _seconds: None)

    with caplog.at_level(logging.WARNING, logger="app.main"):
        main._warmup(attempts=2)

    assert len(calls) == 2
    assert "warmup attempt 1/2 failed" in caplog.text
    assert "warmup attempt 2/2 failed" in caplog.text
    assert "RuntimeError" in caplog.text
