"""Phase 10 demo pass: drive the live API through the demo script.

Checks the exact sequence used in the walkthrough and asserts the response
contract on every step (one approved citation, <=3 sentences, freshness date,
disclaimer, no advice/return claims, no PII echo).

Usage (backend already running)::

    python -m scripts.demo_check
    python -m scripts.demo_check --base-url http://127.0.0.1:8000
    python -m scripts.demo_check --json

Exits with status 1 when any step fails.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from dataclasses import dataclass, field
from typing import Any, Callable

import httpx

from app.config import CORPUS_URLS, settings
from app.response_builder import count_sentences
from app.templates import (
    DISCLAIMER,
    EDUCATION_URL,
    FACTSHEET_URL,
    WELCOME_EXAMPLES,
)

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_DEFAULT_BASE_URL = "http://127.0.0.1:8000"


@dataclass
class StepResult:
    """Outcome of one demo step."""

    name: str
    ok: bool
    detail: str
    response_type: str | None = None
    latency_ms: float | None = None
    failures: list[str] = field(default_factory=list)


# --- validators -------------------------------------------------------------


def _common_failures(data: dict[str, Any]) -> list[str]:
    failures: list[str] = []
    if data.get("disclaimer") != DISCLAIMER:
        failures.append("disclaimer mismatch")
    answer = (data.get("answer") or "").strip()
    if not answer:
        failures.append("empty answer")
    elif count_sentences(answer) > 3:
        failures.append(f"answer has {count_sentences(answer)} sentences")
    return failures


def _citation_url(data: dict[str, Any]) -> str | None:
    citation = data.get("citation") or {}
    return citation.get("url")


def validate_health(data: dict[str, Any]) -> list[str]:
    failures: list[str] = []
    if data.get("status") != "ok":
        failures.append("status is not ok")
    if len(CORPUS_URLS) != 5 or data.get("corpus_count") != 5:
        failures.append("corpus_count is not 5")
    if not data.get("collection_ready"):
        failures.append("collection is not ready (run ingest)")
    if int(data.get("collection_count") or 0) <= 0:
        failures.append("collection is empty")
    return failures


def validate_welcome(data: dict[str, Any]) -> list[str]:
    failures: list[str] = []
    if not (data.get("welcome") or "").strip():
        failures.append("empty welcome line")
    examples = data.get("examples") or []
    if len(examples) != 3:
        failures.append(f"expected 3 examples, got {len(examples)}")
    if data.get("disclaimer") != DISCLAIMER:
        failures.append("disclaimer mismatch")
    return failures


def validate_fact(data: dict[str, Any]) -> list[str]:
    failures = _common_failures(data)
    if data.get("type") != "fact":
        failures.append(f"type is {data.get('type')!r}, expected 'fact'")
    url = _citation_url(data)
    if url is None:
        failures.append("missing citation")
    elif url not in CORPUS_URLS:
        failures.append(f"citation is not an approved URL: {url}")
    updated = data.get("last_updated_from_sources")
    if not updated or not _DATE_RE.match(str(updated)):
        failures.append("missing or malformed last_updated_from_sources")
    return failures


def validate_refusal(data: dict[str, Any]) -> list[str]:
    failures = _common_failures(data)
    if data.get("type") != "refusal":
        failures.append(f"type is {data.get('type')!r}, expected 'refusal'")
    if _citation_url(data) != EDUCATION_URL:
        failures.append("refusal should link the education page")
    answer = (data.get("answer") or "").lower()
    if "%" in answer or "cagr" in answer:
        failures.append("refusal contains a return claim")
    return failures


def validate_performance(data: dict[str, Any]) -> list[str]:
    failures = _common_failures(data)
    if data.get("type") != "performance":
        failures.append(f"type is {data.get('type')!r}, expected 'performance'")
    if _citation_url(data) != FACTSHEET_URL:
        failures.append("performance should link the scheme-information page")
    answer = (data.get("answer") or "").lower()
    if "%" in answer or "cagr" in answer:
        failures.append("performance answer contains a return figure")
    return failures


def validate_out_of_scope(data: dict[str, Any]) -> list[str]:
    failures = _common_failures(data)
    if data.get("type") != "out_of_scope":
        failures.append(f"type is {data.get('type')!r}, expected 'out_of_scope'")
    if data.get("citation") is not None:
        failures.append("out-of-scope answer must not cite a source")
    if "not available in the approved sources" not in (data.get("answer") or ""):
        failures.append("out-of-scope answer does not explain the gap")
    return failures


def validate_pii(data: dict[str, Any], forbidden: str = "") -> list[str]:
    failures = _common_failures(data)
    if data.get("type") != "pii_block":
        failures.append(f"type is {data.get('type')!r}, expected 'pii_block'")
    if data.get("citation") is not None:
        failures.append("PII response must not cite a source")
    if forbidden and forbidden in (data.get("answer") or ""):
        failures.append("PII response echoes the sensitive value")
    return failures


def validate_greeting(data: dict[str, Any]) -> list[str]:
    failures = _common_failures(data)
    if data.get("type") != "greeting":
        failures.append(f"type is {data.get('type')!r}, expected 'greeting'")
    if data.get("citation") is not None:
        failures.append("greeting must not cite a source")
    return failures


# --- steps ------------------------------------------------------------------


@dataclass
class Step:
    name: str
    method: str
    path: str
    validate: Callable[[dict[str, Any]], list[str]]
    body: dict[str, Any] | None = None


def demo_steps() -> list[Step]:
    """The Phase 10 walkthrough: welcome -> factual -> refusals -> scope -> PII."""
    steps = [
        Step("health", "GET", "/health", validate_health),
        Step("welcome", "GET", "/welcome", validate_welcome),
    ]
    for index, question in enumerate(WELCOME_EXAMPLES, start=1):
        # Example 3 (statement download) is a known corpus gap: out_of_scope.
        validator = validate_out_of_scope if index == 3 else validate_fact
        steps.append(
            Step(
                f"welcome example {index}",
                "POST",
                "/chat",
                validator,
                {"message": question},
            )
        )
    steps.extend(
        [
            Step(
                "advice refusal",
                "POST",
                "/chat",
                validate_refusal,
                {"message": "Should I buy HDFC Flexi Cap?"},
            ),
            Step(
                "performance refusal",
                "POST",
                "/chat",
                validate_performance,
                {"message": "What returns will I get from HDFC ELSS?"},
            ),
            Step(
                "out-of-scope scheme",
                "POST",
                "/chat",
                validate_out_of_scope,
                {"message": "What is the expense ratio of SBI Bluechip Fund?"},
            ),
            Step(
                "PII block",
                "POST",
                "/chat",
                lambda data: validate_pii(data, forbidden="ABCDE1234F"),
                {"message": "My PAN is ABCDE1234F"},
            ),
            Step(
                "greeting",
                "POST",
                "/chat",
                validate_greeting,
                {"message": "hi"},
            ),
        ]
    )
    return steps


def _call(client: httpx.Client, step: Step) -> tuple[int, dict[str, Any]]:
    if step.method == "GET":
        response = client.get(step.path)
    else:
        response = client.post(step.path, json=step.body or {})
    return response.status_code, response.json()


def run_steps(
    client: httpx.Client,
    steps: list[Step] | None = None,
) -> list[StepResult]:
    """Execute every demo step against ``client`` and collect results."""
    results: list[StepResult] = []
    for step in steps or demo_steps():
        started = time.perf_counter()
        try:
            status, data = _call(client, step)
        except Exception as exc:  # noqa: BLE001 - report, don't crash the demo
            results.append(
                StepResult(
                    step.name,
                    ok=False,
                    detail=f"request failed: {type(exc).__name__}: {exc}",
                    latency_ms=(time.perf_counter() - started) * 1000,
                    failures=["request failed"],
                )
            )
            continue

        latency = (time.perf_counter() - started) * 1000
        if status != 200:
            results.append(
                StepResult(
                    step.name,
                    ok=False,
                    detail=f"HTTP {status}",
                    latency_ms=latency,
                    failures=[f"HTTP {status}"],
                )
            )
            continue

        failures = step.validate(data)
        results.append(
            StepResult(
                name=step.name,
                ok=not failures,
                detail="ok" if not failures else "; ".join(failures),
                response_type=data.get("type"),
                latency_ms=latency,
                failures=failures,
            )
        )
    return results


def run_demo_check(base_url: str, timeout: float = 120.0) -> list[StepResult]:
    """Run the demo walkthrough against a live server."""
    with httpx.Client(base_url=base_url, timeout=timeout) as client:
        return run_steps(client)


# --- reporting --------------------------------------------------------------


def _print_report(results: list[StepResult], base_url: str) -> None:
    print(f"Phase 10 demo pass - {base_url}")
    print("")

    name_width = max(len(result.name) for result in results) + 2
    print(f"{'step':<{name_width}}{'result':<8}{'type':<15}{'latency':>9}  detail")
    print("-" * (name_width + 8 + 15 + 9 + 8 + 40))

    for result in results:
        latency = f"{result.latency_ms:.0f}ms" if result.latency_ms is not None else "-"
        status = "PASS" if result.ok else "FAIL"
        print(
            f"{result.name:<{name_width}}{status:<8}"
            f"{(result.response_type or '-'):<15}{latency:>9}  {result.detail}"
        )

    passed = sum(1 for result in results if result.ok)
    total = len(results)
    print("")
    print(f"RESULT: {'PASS' if passed == total else 'FAIL'} ({passed}/{total} steps)")
    print(f"collection: {settings.chroma_collection} | model: {settings.embedding_model}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the Phase 10 demo pass.")
    parser.add_argument("--base-url", default=_DEFAULT_BASE_URL)
    parser.add_argument("--timeout", type=float, default=120.0)
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print the results as JSON instead of a table.",
    )
    args = parser.parse_args(argv)

    results = run_demo_check(args.base_url, args.timeout)

    if args.json:
        payload = {
            "base_url": args.base_url,
            "passed": all(result.ok for result in results),
            "steps": [
                {
                    "name": result.name,
                    "ok": result.ok,
                    "type": result.response_type,
                    "latency_ms": round(result.latency_ms or 0, 1),
                    "failures": result.failures,
                }
                for result in results
            ],
        }
        print(json.dumps(payload, indent=2))
    else:
        _print_report(results, args.base_url)

    return 0 if all(result.ok for result in results) else 1


if __name__ == "__main__":
    sys.exit(main())
