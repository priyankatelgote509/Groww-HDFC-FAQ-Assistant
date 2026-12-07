"""Chat orchestration for the API layer (Phase 7).

Routes a message through guardrails first, then retrieval → generation →
response contract. Returns a :class:`ChatOutcome` carrying non-sensitive
telemetry (intent, latency, top score) for structured logging.

Message bodies are never logged.
"""
from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass

from .generation.generator import generate_answer
from .guardrails import Intent, classify
from .pipeline.retriever import retrieve
from .response_builder import build_intent_response, build_response
from .schemas import ChatResponse
from .templates import DISCLAIMER, ERROR_ANSWER, NOT_FOUND_ANSWER

logger = logging.getLogger(__name__)

# Questions about statements / capital gains are a known content gap in the
# approved corpus; if no retrieved context covers them, say so instead of
# generating an unrelated answer.
_STATEMENT_QUERY_RE = re.compile(
    r"\b(?:statement|capital[\s-]?gains?|transaction\s+history)\b",
    re.IGNORECASE,
)
_STATEMENT_CONTEXT_TERMS = (
    "statement",
    "capital gain",
    "capital-gain",
    "transaction history",
)


@dataclass
class ChatOutcome:
    """Response plus non-sensitive telemetry for structured logging."""

    response: ChatResponse
    intent: Intent
    top_score: float | None = None
    latency_ms: float = 0.0
    used_fallback: bool = False


def _elapsed_ms(start: float) -> float:
    return (time.perf_counter() - start) * 1000.0


def _not_found_outcome(intent: Intent, start: float) -> ChatOutcome:
    response = build_response(NOT_FOUND_ANSWER, [], response_type="out_of_scope")
    return ChatOutcome(
        response=response,
        intent=intent,
        latency_ms=_elapsed_ms(start),
    )


def _context_covers_statement(chunks: list) -> bool:
    """True when the chunk that would be cited is actually about statements.

    Only the top chunk is considered: a lower-ranked glossary entry that merely
    mentions "capital gains" must not make an unrelated answer look grounded.
    """
    if not chunks:
        return False
    top = chunks[0]
    text = (getattr(top, "text", "") or "").lower()
    section = str(getattr(top, "metadata", {}).get("section", "") or "").lower()
    return any(term in f"{section} {text}" for term in _STATEMENT_CONTEXT_TERMS)


def answer_message(message: str) -> ChatOutcome:
    """Answer one chat message through the guarded RAG pipeline."""
    start = time.perf_counter()
    intent = Intent.FACT

    try:
        intent = classify(message)

        if intent is not Intent.FACT:
            return ChatOutcome(
                response=build_intent_response(intent),
                intent=intent,
                latency_ms=_elapsed_ms(start),
            )

        chunks = retrieve(message)
        if not chunks or chunks[0].low_confidence:
            return _not_found_outcome(intent, start)

        if _STATEMENT_QUERY_RE.search(message) and not _context_covers_statement(chunks):
            return _not_found_outcome(intent, start)

        result = generate_answer(message, chunks)
        response = build_response(
            result.answer,
            chunks,
            response_type="fact",
            source_url=result.source_url,
            source_title=result.source_title,
        )
        return ChatOutcome(
            response=response,
            intent=intent,
            top_score=chunks[0].score,
            latency_ms=_elapsed_ms(start),
            used_fallback=result.used_fallback,
        )
    except Exception as exc:  # noqa: BLE001 - API must not crash
        # Log only the exception type: never the question text (privacy).
        logger.error("chat pipeline failed: %s", type(exc).__name__)
        return ChatOutcome(
            response=ChatResponse(
                answer=ERROR_ANSWER,
                citation=None,
                last_updated_from_sources=None,
                type="error",
                disclaimer=DISCLAIMER,
            ),
            intent=intent,
            latency_ms=_elapsed_ms(start),
        )
