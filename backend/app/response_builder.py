"""Post-generation response contract enforcement (Phase 6).

Turns a raw model answer into a deterministic :class:`ChatResponse`: at most
three sentences, exactly one approved citation, the freshness stamp, and the
facts-only disclaimer. Any violation falls back safely using the top retrieved
chunk's source.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any, Sequence

from .config import CORPUS_URLS
from .guardrails import Intent
from .schemas import ChatResponse, Citation
from .templates import (
    ADVICE_ANSWER,
    DISCLAIMER,
    EDUCATION_TITLE,
    EDUCATION_URL,
    FACTSHEET_TITLE,
    FACTSHEET_URL,
    GREETING_ANSWER,
    NOT_FOUND_ANSWER,
    OUT_OF_SCOPE_ANSWER,
    PERFORMANCE_ANSWER,
    PII_ANSWER,
)

MAX_SENTENCES = 3

_ALLOWED_TYPES = {
    "fact",
    "refusal",
    "performance",
    "pii_block",
    "out_of_scope",
    "greeting",
    "error",
}

_URL_RE = re.compile(r"https?://[^\s)\]>\"']+")
_DECIMAL = "\u0000"
_ABBREVIATIONS = {"rs", "mr", "mrs", "ms", "dr", "no", "vs", "eg", "ie", "etc"}


# --- Text helpers ----------------------------------------------------------


def _clean(text: str) -> str:
    """Remove inline URLs, source labels, and freshness lines from answer text."""
    cleaned = text or ""
    cleaned = re.sub(
        r"(?i)last\s+updated\s+from\s+sources\s*:?\s*\d{4}-\d{2}-\d{2}",
        " ",
        cleaned,
    )
    cleaned = re.sub(r"(?i)last\s+updated\s+from\s+sources\s*:?", " ", cleaned)
    cleaned = _URL_RE.sub(" ", cleaned)
    cleaned = re.sub(r"(?im)^\s*sources?\s*:.*$", " ", cleaned)
    cleaned = re.sub(r"(?i)\bsources?\s*:\s*", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def _split_sentences(text: str) -> list[str]:
    if not text:
        return []
    protected = re.sub(r"(?<=\d)\.(?=\d)", _DECIMAL, text)
    parts = re.split(r"(?<=[.!?])\s+", protected)

    sentences: list[str] = []
    buffer = ""
    for part in parts:
        candidate = f"{buffer} {part}".strip() if buffer else part.strip()
        if not candidate:
            continue
        last = re.split(r"\s+", candidate)[-1].lower().rstrip(".!?")
        if last in _ABBREVIATIONS:
            buffer = candidate
            continue
        sentences.append(candidate.replace(_DECIMAL, "."))
        buffer = ""
    if buffer:
        sentences.append(buffer.replace(_DECIMAL, "."))
    return [sentence.strip() for sentence in sentences if sentence.strip()]


def _limit_sentences(text: str, limit: int = MAX_SENTENCES) -> str:
    sentences = _split_sentences(text)
    if not sentences:
        return ""
    return " ".join(sentences[:limit]).strip()


def count_sentences(text: str) -> int:
    """Number of sentences in ``text`` (used by the Phase 9 evaluation)."""
    return len(_split_sentences(text))


# --- Citation / date helpers ----------------------------------------------


def _date_from(value: Any) -> str | None:
    text = str(value or "")
    if re.match(r"^\d{4}-\d{2}-\d{2}", text):
        return text[:10]
    return None


def _resolve_date(fetched_at: Any, chunks: Sequence[Any]) -> str:
    date = _date_from(fetched_at)
    if date:
        return date
    dates = [
        _date_from((getattr(chunk, "metadata", {}) or {}).get("fetched_at"))
        for chunk in chunks
    ]
    present = [value for value in dates if value]
    if present:
        return max(present)
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _chunk_sources(chunks: Sequence[Any]) -> list[tuple[str, str]]:
    sources: list[tuple[str, str]] = []
    for chunk in chunks:
        metadata = getattr(chunk, "metadata", {}) or {}
        url = str(metadata.get("source_url", "") or "")
        if url:
            sources.append((url, str(metadata.get("page_title", "") or "")))
    return sources


def _choose_citation(
    source_url: str | None,
    raw_answer: str,
    chunks: Sequence[Any],
    source_title: str | None = None,
) -> Citation | None:
    allowed = set(CORPUS_URLS)
    sources = _chunk_sources(chunks)
    titles: dict[str, str] = {}
    for url, title in sources:
        titles.setdefault(url, title)

    def make(url: str, hint: str = "") -> Citation | None:
        if not url or url not in allowed:
            return None
        return Citation(title=titles.get(url) or hint or "Approved source", url=url)

    if source_url:
        citation = make(str(source_url), source_title or "")
        if citation:
            return citation

    for match in _URL_RE.findall(raw_answer or ""):
        citation = make(match.rstrip(".,;:!?"))
        if citation:
            return citation

    for url, title in sources:
        citation = make(url, title)
        if citation:
            return citation
    return None


def _fallback_from_chunks(chunks: Sequence[Any], date: str) -> ChatResponse:
    allowed = set(CORPUS_URLS)
    for chunk in chunks:
        metadata = getattr(chunk, "metadata", {}) or {}
        url = str(metadata.get("source_url", "") or "")
        if url not in allowed:
            continue
        body = (getattr(chunk, "text", "") or "").split("\n", 1)[-1]
        body = _limit_sentences(_clean(body))
        if not body:
            continue
        return ChatResponse(
            answer=body,
            citation=Citation(
                title=str(metadata.get("page_title", "") or "Approved source"),
                url=url,
            ),
            last_updated_from_sources=date,
            type="fact",
            disclaimer=DISCLAIMER,
        )
    return ChatResponse(
        answer=NOT_FOUND_ANSWER,
        citation=None,
        last_updated_from_sources=None,
        type="out_of_scope",
        disclaimer=DISCLAIMER,
    )


# --- Public builders -------------------------------------------------------


def build_response(
    raw_answer: str,
    chunks: list | Sequence[Any] | None,
    response_type: str = "fact",
    *,
    source_url: str | None = None,
    source_title: str | None = None,
    fetched_at: Any = None,
) -> ChatResponse:
    """Enforce the response contract on a raw answer.

    ``fact`` answers get exactly one approved citation, a freshness date, and
    the disclaimer; all other types get a cleaned, trimmed answer plus the
    disclaimer (and an optional guidance link).
    """
    chunks = list(chunks or [])
    if response_type not in _ALLOWED_TYPES:
        response_type = "fact"

    if response_type == "fact":
        answer = _limit_sentences(_clean(raw_answer))
        citation = _choose_citation(source_url, raw_answer, chunks, source_title)
        date = _resolve_date(fetched_at, chunks)
        if not answer or citation is None:
            return _fallback_from_chunks(chunks, date)
        return ChatResponse(
            answer=answer,
            citation=citation,
            last_updated_from_sources=date,
            type="fact",
            disclaimer=DISCLAIMER,
        )

    answer = _limit_sentences(_clean(raw_answer)) or NOT_FOUND_ANSWER
    citation = None
    if source_url:
        citation = Citation(title=source_title or "More information", url=source_url)
    return ChatResponse(
        answer=answer,
        citation=citation,
        last_updated_from_sources=None,
        type=response_type,
        disclaimer=DISCLAIMER,
    )


_INTENT_SPECS: dict[Intent, tuple[str, str | None, str | None]] = {
    Intent.REFUSAL: (ADVICE_ANSWER, EDUCATION_URL, EDUCATION_TITLE),
    Intent.PERFORMANCE: (PERFORMANCE_ANSWER, FACTSHEET_URL, FACTSHEET_TITLE),
    Intent.PII_BLOCK: (PII_ANSWER, None, None),
    Intent.OUT_OF_SCOPE: (OUT_OF_SCOPE_ANSWER, None, None),
    Intent.GREETING: (GREETING_ANSWER, None, None),
}


def build_intent_response(intent: Intent) -> ChatResponse:
    """Build the deterministic response for a non-fact guardrail intent."""
    if intent is Intent.FACT:
        raise ValueError("use build_response() for fact answers")
    answer, url, title = _INTENT_SPECS[intent]
    return build_response(
        answer,
        [],
        response_type=intent.value,
        source_url=url,
        source_title=title,
    )
