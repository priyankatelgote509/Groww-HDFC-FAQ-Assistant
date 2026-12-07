"""Stage 4 — Retrieval.

Embeds the user query, searches ChromaDB for the top-k chunks (optionally
filtered to a detected scheme), and applies the confidence gate from
``settings.sim_threshold``.

CLI (run from ``backend/``)::

    python -m app.pipeline.retriever "expense ratio of HDFC Large Cap Fund"
"""
from __future__ import annotations

import logging
import re
import sys
from dataclasses import dataclass, field
from typing import Any

from ..config import settings
from .embedder import embed_query
from .store import query as store_query

logger = logging.getLogger(__name__)


@dataclass
class RetrievedChunk:
    """A retrieved chunk with its similarity score and confidence flag."""

    text: str
    metadata: dict[str, Any] = field(default_factory=dict)
    score: float = 0.0
    low_confidence: bool = False


# Canonical scheme names as stored in chunk metadata (from the Key facts block).
_LARGE_CAP = "HDFC Large Cap Fund Direct Growth"
_FLEXI_CAP = "HDFC Flexi Cap Direct Plan Growth"
_ELSS = "HDFC ELSS Tax Saver Fund Direct Plan Growth"
_MID_CAP = "HDFC Mid Cap Fund Direct Growth"

_SCHEME_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\blarge[\s-]?cap\b", re.IGNORECASE), _LARGE_CAP),
    (re.compile(r"\bflexi[\s-]?cap\b|\bequity fund\b", re.IGNORECASE), _FLEXI_CAP),
    (re.compile(r"\belss\b|\btax saver\b", re.IGNORECASE), _ELSS),
    (re.compile(r"\bmid[\s-]?cap\b", re.IGNORECASE), _MID_CAP),
)

# General questions handled by the FAQ layer rather than a single scheme chunk.
_GENERAL_FAQ_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bdownload\b.*\bstatement\b", re.IGNORECASE),
    re.compile(r"\bstatement\b.*\bdownload\b", re.IGNORECASE),
    re.compile(r"\bcapital[\s-]?gains?\b", re.IGNORECASE),
    re.compile(r"\baccount statement\b", re.IGNORECASE),
    re.compile(r"\bhow to (invest|download)\b", re.IGNORECASE),
)


def detect_scheme(query: str) -> str | None:
    """Return the canonical scheme name mentioned in the query, if any."""
    for pattern, scheme in _SCHEME_PATTERNS:
        if pattern.search(query):
            return scheme
    return None


def is_general_faq(query: str) -> bool:
    """True for known general questions (e.g. statement download)."""
    return any(pattern.search(query) for pattern in _GENERAL_FAQ_PATTERNS)


def retrieve(
    query: str,
    *,
    k: int | None = None,
    use_filter: bool = True,
) -> list[RetrievedChunk]:
    """Retrieve top-k chunks for ``query`` with an optional scheme filter."""
    k = k or settings.top_k
    vector = embed_query(query)

    scheme = detect_scheme(query) if use_filter else None
    where = {"scheme": scheme} if scheme else None

    hits = store_query(vector, k=k, where=where)
    if where and not hits:
        # Never let an over-eager filter starve retrieval.
        logger.debug("scheme filter %r returned nothing; retrying unfiltered", scheme)
        hits = store_query(vector, k=k, where=None)

    chunks = [
        RetrievedChunk(
            text=hit.get("text", ""),
            metadata=hit.get("metadata", {}) or {},
            score=float(hit.get("score", 0.0)),
        )
        for hit in hits
    ]

    best_score = chunks[0].score if chunks else 0.0
    low_confidence = best_score < settings.sim_threshold and not is_general_faq(query)
    for chunk in chunks:
        chunk.low_confidence = low_confidence

    logger.debug(
        "retrieve: scheme=%r k=%d hits=%d best=%.3f low_confidence=%s",
        scheme,
        k,
        len(chunks),
        best_score,
        low_confidence,
    )
    return chunks


def _main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    query = " ".join(sys.argv[1:]).strip() or "expense ratio of HDFC Large Cap Fund"
    chunks = retrieve(query)

    if not chunks:
        print(f"Query: {query}")
        print("No results (is the collection seeded? run `python -m scripts.ingest`).")
        return

    print(f"Query: {query}")
    print(f"low_confidence: {chunks[0].low_confidence}")
    for index, chunk in enumerate(chunks, start=1):
        metadata = chunk.metadata
        body = chunk.text.splitlines()[-1] if chunk.text else ""
        print(
            f"{index}. score={chunk.score:.3f} | "
            f"{metadata.get('scheme', '?')} | {metadata.get('section', '?')}"
        )
        print(f"   {body[:180]}")


if __name__ == "__main__":
    _main()
