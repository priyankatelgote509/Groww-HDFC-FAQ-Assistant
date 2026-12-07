"""Stage 2 — Chunking.

Splits each loaded :class:`~app.pipeline.loader.Document` into heading-aware
chunks (~400–600 tokens, ~50–80 token overlap) with rich metadata, and
prepends a ``"<Scheme> › <Section>"`` context header to every chunk.

CLI (run from ``backend/``)::

    python -m app.pipeline.chunker
"""
from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import dataclass, field
from typing import Any, Iterable

from ..config import CORPUS
from .loader import Document, Section, load_documents

logger = logging.getLogger(__name__)

# Token budget. Words are a proxy: ~1.3 tokens per word for English text.
TOKENS_PER_WORD = 1.3
TARGET_TOKENS = 500
MAX_TOKENS = 600
OVERLAP_TOKENS = 60
TARGET_WORDS = int(TARGET_TOKENS / TOKENS_PER_WORD)   # ~384
MAX_WORDS = int(MAX_TOKENS / TOKENS_PER_WORD)         # ~461
OVERLAP_WORDS = int(OVERLAP_TOKENS / TOKENS_PER_WORD)  # ~46
MIN_TAIL_WORDS = 20

# Sections that are out of scope or would introduce performance claims. The
# PRD forbids computing/comparing returns, so these are not indexed.
EXCLUDED_SECTION_PATTERNS = (
    r"returns?\s+calculator",
    r"returns?\s*(and|&)\s*rankings",
    r"historic returns",
    r"compare similar funds",
    r"list of hdfc mutual fund",
    r"amc/fund houses",
    r"fund categories",
    r"view mutual funds from other amcs",
    r"why invest with groww",
)
_EXCLUDED_SECTION_RE = re.compile("|".join(EXCLUDED_SECTION_PATTERNS), re.IGNORECASE)

APPROVED_SCHEME_NAMES = tuple(
    str(page["scheme"]).lower()
    for page in CORPUS
    if str(page["scheme"]).lower() != "hdfc mutual fund"
)


@dataclass
class Chunk:
    """A retrieval unit with citation metadata (architecture.md §4.2/§7.2)."""

    chunk_id: str
    text: str
    metadata: dict[str, Any] = field(default_factory=dict)


def estimate_tokens(text: str) -> int:
    """Approximate token count from whitespace-separated words."""
    return max(1, int(len(text.split()) * TOKENS_PER_WORD))


def _clean(text: str) -> str:
    return " ".join(text.split())


def _split_sentences(text: str) -> list[str]:
    cleaned = _clean(text)
    if not cleaned:
        return []
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+", cleaned) if part.strip()]


def _word_windows(text: str, target_words: int, overlap_words: int) -> list[str]:
    """Fallback split for very long sentences without punctuation."""
    words = text.split()
    if len(words) <= MAX_WORDS:
        return [text]
    step = max(1, target_words - overlap_words)
    return [" ".join(words[i : i + target_words]) for i in range(0, len(words), step)]


def split_text(
    text: str,
    *,
    target_words: int = TARGET_WORDS,
    overlap_words: int = OVERLAP_WORDS,
) -> list[str]:
    """Pack text into overlapping, sentence-aware chunks."""
    sentences: list[str] = []
    for sentence in _split_sentences(text):
        sentences.extend(_word_windows(sentence, target_words, overlap_words))

    if not sentences:
        return []

    chunks: list[str] = []
    current: list[str] = []
    current_words = 0

    for sentence in sentences:
        sentence_words = len(sentence.split())
        if current and current_words + sentence_words > target_words:
            chunks.append(" ".join(current))

            # Carry the tail sentences forward as overlap.
            overlap: list[str] = []
            overlap_count = 0
            for previous in reversed(current):
                if overlap_count >= overlap_words:
                    break
                overlap.insert(0, previous)
                overlap_count += len(previous.split())
            current = overlap
            current_words = overlap_count

        current.append(sentence)
        current_words += sentence_words

    if current:
        chunks.append(" ".join(current))

    # Merge a tiny trailing chunk into its predecessor.
    if len(chunks) >= 2 and len(chunks[-1].split()) < MIN_TAIL_WORDS:
        chunks[-2] = f"{chunks[-2]} {chunks[-1]}".strip()
        chunks.pop()

    return chunks


def _display_scheme(document: Document) -> str:
    """Prefer the full scheme name from the Key facts block."""
    for section in document.sections:
        if section.heading.strip().lower() == "key facts":
            for line in section.text.splitlines():
                if line.strip().lower().startswith("scheme:"):
                    return line.split(":", 1)[1].strip()
    for line in document.text.splitlines():
        if line.strip().lower().startswith("scheme:"):
            return line.split(":", 1)[1].strip()
    return document.scheme or document.title


def _chunk_id(source_url: str, section: str, index: int, text: str) -> str:
    """Deterministic, content-addressed chunk id."""
    payload = f"{source_url}|{section}|{index}|{text}".encode("utf-8")
    return hashlib.sha1(payload).hexdigest()[:16]


def _is_excluded_section(heading: str) -> bool:
    return bool(_EXCLUDED_SECTION_RE.search(heading))


def _is_out_of_scope_scheme_heading(heading: str, document: Document) -> bool:
    """Skip AMC-page scheme blocks that are not one of the five approved schemes."""
    if document.scheme.strip().lower() != "hdfc mutual fund":
        return False
    candidate = heading.strip().lower()
    if not candidate.startswith("hdfc ") or candidate == "hdfc mutual fund":
        return False
    return not any(name in candidate for name in APPROVED_SCHEME_NAMES)


def _make_chunk(document: Document, scheme: str, heading: str, index: int, body: str) -> Chunk:
    header = f"{scheme} › {heading}"
    chunk_text = f"{header}\n{body}".strip()
    chunk_id = _chunk_id(document.url, heading, index, chunk_text)
    return Chunk(
        chunk_id=chunk_id,
        text=chunk_text,
        metadata={
            "chunk_id": chunk_id,
            "source_url": document.url,
            "page_title": document.title,
            "scheme": scheme,
            "section": heading,
            "fetched_at": document.fetched_at,
            "chunk_index": index,
            "token_estimate": estimate_tokens(chunk_text),
        },
    )


def _chunk_key_facts(document: Document, scheme: str, section: Section) -> list[Chunk]:
    """Turn each ``Label: value`` fact line into its own precisely-labelled chunk."""
    chunks: list[Chunk] = []
    for line in section.text.splitlines():
        line = " ".join(line.split())
        if not line or ":" not in line:
            continue
        label, value = line.split(":", 1)
        label = label.strip()
        value = value.strip()
        if not label or not value:
            continue
        chunks.append(_make_chunk(document, scheme, label, 0, f"{label}: {value}"))

    if chunks:
        return chunks
    return [
        _make_chunk(document, scheme, "Key facts", index, body)
        for index, body in enumerate(split_text(section.text))
    ]


def chunk_document(document: Document) -> list[Chunk]:
    """Split one document into heading-aware chunks."""
    scheme = _display_scheme(document)
    sections: list[Section] = document.sections or [
        Section(heading="Overview", level=1, text=document.text)
    ]

    chunks: list[Chunk] = []
    for section in sections:
        heading = section.heading.strip() or "Overview"

        if _is_excluded_section(heading):
            logger.debug("skipping excluded section: %s", heading)
            continue
        if _is_out_of_scope_scheme_heading(heading, document):
            logger.debug("skipping out-of-scope scheme section: %s", heading)
            continue

        if heading.lower() == "key facts":
            chunks.extend(_chunk_key_facts(document, scheme, section))
            continue

        # Skip trivial label-only sections (e.g. category chips on the AMC page).
        if len(section.text.split()) <= 3:
            logger.debug("skipping trivial section: %s", heading)
            continue

        for index, body in enumerate(split_text(section.text)):
            chunks.append(_make_chunk(document, scheme, heading, index, body))

    # Drop exact duplicate chunks (e.g. repeated "Fund house" blocks).
    deduped: list[Chunk] = []
    seen_text: set[str] = set()
    for chunk in chunks:
        if chunk.text in seen_text:
            continue
        seen_text.add(chunk.text)
        deduped.append(chunk)
    return deduped


def chunk_documents(documents: Iterable[Document]) -> list[Chunk]:
    """Split many documents into a single chunk list."""
    chunks: list[Chunk] = []
    for document in documents:
        document_chunks = chunk_document(document)
        logger.info(
            "chunked %s: %d chunks from %d sections",
            document.url,
            len(document_chunks),
            len(document.sections),
        )
        chunks.extend(document_chunks)
    return chunks


def _main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    documents = load_documents()
    total = 0
    for document in documents:
        chunks = chunk_document(document)
        total += len(chunks)
        print(f"{document.scheme or document.title}: {len(chunks)} chunks")
        for chunk in chunks[:2]:
            meta = chunk.metadata
            print(
                f"  [{chunk.chunk_id}] section={meta['section']!r} "
                f"~{meta['token_estimate']} tokens"
            )
            preview = chunk.text.replace("\n", " | ")
            print(f"    {preview[:280]}")

    print(f"Total chunks: {total}")


if __name__ == "__main__":
    _main()
