"""Stage 5 — Generation.

Calls Groq (``settings.groq_model``) with retrieved context, low temperature,
one retry on timeout/5xx, and a grounded safe fallback when the call fails.

CLI (run from ``backend/``)::

    python -m app.generation.generator "What is the expense ratio of HDFC Large Cap Fund?"
"""
from __future__ import annotations

import logging
import re
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Sequence

from ..config import settings
from ..pipeline.retriever import retrieve
from .prompts import NOT_FOUND_ANSWER, SYSTEM_PROMPT, build_user_prompt

logger = logging.getLogger(__name__)

TEMPERATURE = 0.1
MAX_TOKENS = 300
MAX_ATTEMPTS = 2
RETRY_DELAY_SECONDS = 0.5

_URL_RE = re.compile(r"https?://[^\s)\]>\"']+")
_TRAILING_PUNCT = ".,;:!?"

_client = None


@dataclass
class GenerationResult:
    """Raw generated answer plus the single source chosen for citation."""

    answer: str
    source_url: str | None = None
    source_title: str | None = None
    model: str = ""
    used_fallback: bool = False
    error: str | None = None
    chunks: list[Any] = field(default_factory=list, repr=False)


def _get_client():
    """Create and cache the Groq client."""
    global _client
    if _client is None:
        from groq import Groq

        _client = Groq(api_key=settings.groq_api_key)
    return _client


def _metadata(chunk: Any) -> dict[str, Any]:
    return getattr(chunk, "metadata", {}) or {}


def sources_date(chunks: Sequence[Any]) -> str:
    """Latest ``fetched_at`` date (YYYY-MM-DD) across the retrieved chunks."""
    dates: list[str] = []
    for chunk in chunks:
        value = str(_metadata(chunk).get("fetched_at", ""))
        if re.match(r"^\d{4}-\d{2}-\d{2}", value):
            dates.append(value[:10])
    if dates:
        return max(dates)
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _is_retryable(exc: Exception) -> bool:
    """Timeout / connection / rate-limit / 5xx errors are worth one retry."""
    if isinstance(exc, (TimeoutError, ConnectionError)):
        return True
    name = type(exc).__name__
    if name in {
        "APITimeoutError",
        "APIConnectionError",
        "InternalServerError",
        "RateLimitError",
    }:
        return True
    status = getattr(exc, "status_code", None)
    return isinstance(status, int) and status >= 500


def _call_groq(question: str, chunks: Sequence[Any], sources_date_value: str) -> str:
    if not settings.groq_api_key:
        raise RuntimeError("GROQ_API_KEY is not set")

    client = _get_client()
    response = client.chat.completions.create(
        model=settings.groq_model,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": build_user_prompt(question, chunks, sources_date_value),
            },
        ],
        temperature=TEMPERATURE,
        max_tokens=MAX_TOKENS,
    )
    content = response.choices[0].message.content or ""
    return content.strip()


def _generate_with_retry(
    question: str,
    chunks: Sequence[Any],
    sources_date_value: str,
) -> str:
    last_exc: Exception | None = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            return _call_groq(question, chunks, sources_date_value)
        except Exception as exc:  # noqa: BLE001 - classified below
            last_exc = exc
            if attempt >= MAX_ATTEMPTS or not _is_retryable(exc):
                raise
            logger.warning(
                "Groq call failed (attempt %d/%d): %s; retrying",
                attempt,
                MAX_ATTEMPTS,
                exc,
            )
            time.sleep(RETRY_DELAY_SECONDS)
    raise last_exc  # pragma: no cover - loop always returns or raises


def _pick_source(answer: str, chunks: Sequence[Any]) -> tuple[str | None, str | None]:
    """Return the one source URL cited in ``answer`` (else the top chunk's)."""
    candidates: list[tuple[str, str]] = []
    for chunk in chunks:
        metadata = _metadata(chunk)
        url = str(metadata.get("source_url", "") or "")
        if url:
            candidates.append((url, str(metadata.get("page_title", "") or "")))

    for match in _URL_RE.findall(answer or ""):
        cleaned = match.rstrip(_TRAILING_PUNCT)
        for url, title in candidates:
            if cleaned == url or cleaned.rstrip("/") == url.rstrip("/"):
                return url, title

    if candidates:
        return candidates[0]
    return None, None


def _fallback_answer(chunks: Sequence[Any], sources_date_value: str) -> str:
    """Grounded answer built from the top chunk when generation is unavailable."""
    if not chunks:
        return NOT_FOUND_ANSWER
    top = chunks[0]
    body = (getattr(top, "text", "") or "").split("\n", 1)[-1].strip()
    url = str(_metadata(top).get("source_url", "") or "")
    parts = [body or NOT_FOUND_ANSWER]
    if url:
        parts.append(f"Source: {url}")
    parts.append(f"Last updated from sources: {sources_date_value}")
    return "\n\n".join(parts)


def generate_answer(question: str, chunks: Sequence[Any]) -> GenerationResult:
    """Generate a grounded, cited answer from retrieved chunks.

    Never raises: on any Groq failure it returns a safe fallback answer built
    from the top retrieved chunk (or a not-found message when there is none).
    """
    chunks = list(chunks or [])
    if not chunks:
        return GenerationResult(
            answer=NOT_FOUND_ANSWER,
            model=settings.groq_model,
            used_fallback=True,
            error="no retrieved context",
        )

    date_value = sources_date(chunks)

    try:
        answer = _generate_with_retry(question, chunks, date_value)
    except Exception as exc:  # noqa: BLE001 - fallback is the contract
        logger.warning("generation failed, using grounded fallback: %s", exc)
        url, title = _pick_source("", chunks)
        return GenerationResult(
            answer=_fallback_answer(chunks, date_value),
            source_url=url,
            source_title=title,
            model=settings.groq_model,
            used_fallback=True,
            error=str(exc),
            chunks=chunks,
        )

    if not answer:
        logger.warning("generation returned an empty answer, using fallback")
        url, title = _pick_source("", chunks)
        return GenerationResult(
            answer=_fallback_answer(chunks, date_value),
            source_url=url,
            source_title=title,
            model=settings.groq_model,
            used_fallback=True,
            error="empty model response",
            chunks=chunks,
        )

    url, title = _pick_source(answer, chunks)
    return GenerationResult(
        answer=answer,
        source_url=url,
        source_title=title,
        model=settings.groq_model,
        used_fallback=False,
        chunks=chunks,
    )


def _main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    question = " ".join(sys.argv[1:]).strip()
    if not question:
        print('Usage: python -m app.generation.generator "<question>"')
        return

    chunks = retrieve(question)
    result = generate_answer(question, chunks)

    print(f"Question: {question}")
    print(f"Model: {result.model} | fallback: {result.used_fallback}")
    if result.error:
        print(f"Note: {result.error}")
    print("-" * 72)
    print(result.answer)
    print("-" * 72)
    if result.source_url:
        print(f"Source: {result.source_title or ''} {result.source_url}".strip())
    if chunks:
        print("Retrieved:")
        for index, chunk in enumerate(chunks, start=1):
            metadata = chunk.metadata or {}
            print(
                f"  {index}. {chunk.score:.3f} | {metadata.get('scheme')} | "
                f"{metadata.get('section')}"
            )


if __name__ == "__main__":
    _main()
