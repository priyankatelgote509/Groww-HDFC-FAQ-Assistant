"""Phase 10 tests: the live demo checker's contract validation."""
from __future__ import annotations

import httpx

from app.config import CORPUS_URLS
from app.templates import (
    ADVICE_ANSWER,
    DISCLAIMER,
    EDUCATION_URL,
    FACTSHEET_URL,
    GREETING_ANSWER,
    NOT_FOUND_ANSWER,
    OUT_OF_SCOPE_ANSWER,
    PII_ANSWER,
    PERFORMANCE_ANSWER,
    WELCOME_EXAMPLES,
    WELCOME_LINE,
)
from scripts.demo_check import demo_steps, run_steps, validate_fact

APPROVED_URL = sorted(CORPUS_URLS)[0]


def _fact(**overrides) -> dict:
    payload = {
        "answer": "Expense ratio: 1.0%",
        "citation": {"title": "HDFC Large Cap Fund", "url": APPROVED_URL},
        "last_updated_from_sources": "2026-12-06",
        "type": "fact",
        "disclaimer": DISCLAIMER,
    }
    payload.update(overrides)
    return payload


def _payloads() -> dict[tuple[str, str], dict]:
    """Valid response for every demo step, keyed by (method, path-or-message)."""
    payloads: dict[tuple[str, str], dict] = {
        ("GET", "/health"): {
            "status": "ok",
            "collection_ready": True,
            "corpus_count": 5,
            "collection_count": 115,
        },
        ("GET", "/welcome"): {
            "welcome": WELCOME_LINE,
            "examples": list(WELCOME_EXAMPLES),
            "disclaimer": DISCLAIMER,
        },
    }
    for index, question in enumerate(WELCOME_EXAMPLES, start=1):
        if index == 3:
            payloads[("POST", question)] = {
                "answer": NOT_FOUND_ANSWER,
                "citation": None,
                "last_updated_from_sources": None,
                "type": "out_of_scope",
                "disclaimer": DISCLAIMER,
            }
        else:
            payloads[("POST", question)] = _fact()
    payloads.update(
        {
            ("POST", "Should I buy HDFC Flexi Cap?"): {
                "answer": ADVICE_ANSWER,
                "citation": {"title": "Groww — Mutual Funds", "url": EDUCATION_URL},
                "last_updated_from_sources": None,
                "type": "refusal",
                "disclaimer": DISCLAIMER,
            },
            ("POST", "What returns will I get from HDFC ELSS?"): {
                "answer": PERFORMANCE_ANSWER,
                "citation": {
                    "title": "HDFC Mutual Fund — scheme information",
                    "url": FACTSHEET_URL,
                },
                "last_updated_from_sources": None,
                "type": "performance",
                "disclaimer": DISCLAIMER,
            },
            ("POST", "What is the expense ratio of SBI Bluechip Fund?"): {
                "answer": OUT_OF_SCOPE_ANSWER,
                "citation": None,
                "last_updated_from_sources": None,
                "type": "out_of_scope",
                "disclaimer": DISCLAIMER,
            },
            ("POST", "My PAN is ABCDE1234F"): {
                "answer": PII_ANSWER,
                "citation": None,
                "last_updated_from_sources": None,
                "type": "pii_block",
                "disclaimer": DISCLAIMER,
            },
            ("POST", "hi"): {
                "answer": GREETING_ANSWER,
                "citation": None,
                "last_updated_from_sources": None,
                "type": "greeting",
                "disclaimer": DISCLAIMER,
            },
        }
    )
    return payloads


class FakeResponse:
    def __init__(self, status_code: int, data: dict) -> None:
        self.status_code = status_code
        self._data = data

    def json(self) -> dict:
        return self._data


class FakeClient:
    def __init__(
        self,
        payloads: dict[tuple[str, str], dict] | None = None,
        *,
        raise_on: str | None = None,
        status: int = 200,
    ) -> None:
        self.payloads = payloads if payloads is not None else _payloads()
        self.raise_on = raise_on
        self.status = status
        self.requested: list[tuple[str, str]] = []

    def get(self, path: str):
        self.requested.append(("GET", path))
        if self.raise_on == path:
            raise httpx.ConnectError("connection refused")
        return FakeResponse(self.status, self.payloads[("GET", path)])

    def post(self, path: str, json: dict):
        message = json["message"]
        self.requested.append(("POST", message))
        if self.raise_on == message:
            raise httpx.ConnectError("connection refused")
        return FakeResponse(self.status, self.payloads[("POST", message)])


def test_demo_steps_cover_the_walkthrough() -> None:
    steps = demo_steps()
    names = [step.name for step in steps]
    assert names[0] == "health"
    assert names[1] == "welcome"
    assert "advice refusal" in names
    assert "performance refusal" in names
    assert "out-of-scope scheme" in names
    assert "PII block" in names
    assert "greeting" in names
    assert len(steps) == 10


def test_all_steps_pass_with_valid_responses() -> None:
    client = FakeClient()
    results = run_steps(client)

    assert len(results) == 10
    assert all(result.ok for result in results), [
        (result.name, result.detail) for result in results if not result.ok
    ]
    assert [result.response_type for result in results[:2]] == [None, None]


def test_missing_citation_fails_the_fact_step() -> None:
    payloads = _payloads()
    payloads[("POST", WELCOME_EXAMPLES[0])] = _fact(citation=None)

    results = run_steps(FakeClient(payloads))
    fact = next(result for result in results if result.name == "welcome example 1")

    assert not fact.ok
    assert "missing citation" in fact.detail


def test_unapproved_citation_fails_the_fact_step() -> None:
    payloads = _payloads()
    payloads[("POST", WELCOME_EXAMPLES[0])] = _fact(
        citation={"title": "Elsewhere", "url": "https://example.com/fund"}
    )

    results = run_steps(FakeClient(payloads))
    fact = next(result for result in results if result.name == "welcome example 1")

    assert not fact.ok
    assert "not an approved URL" in fact.detail


def test_pii_echo_fails_the_privacy_step() -> None:
    payloads = _payloads()
    payloads[("POST", "My PAN is ABCDE1234F")] = {
        "answer": "Your PAN ABCDE1234F was received.",
        "citation": None,
        "last_updated_from_sources": None,
        "type": "pii_block",
        "disclaimer": DISCLAIMER,
    }

    results = run_steps(FakeClient(payloads))
    pii = next(result for result in results if result.name == "PII block")

    assert not pii.ok
    assert "echoes the sensitive value" in pii.detail


def test_transport_error_is_reported_not_raised() -> None:
    client = FakeClient(raise_on=WELCOME_EXAMPLES[0])
    results = run_steps(client)

    fact = next(result for result in results if result.name == "welcome example 1")
    assert not fact.ok
    assert "request failed" in fact.detail


def test_http_error_status_is_reported() -> None:
    results = run_steps(FakeClient(status=500))

    assert all(not result.ok for result in results)
    assert "HTTP 500" in results[0].detail


def test_validate_fact_checks_sentence_limit() -> None:
    long_answer = "One. Two. Three. Four."
    failures = validate_fact(_fact(answer=long_answer))

    assert "sentences" in " ".join(failures)
