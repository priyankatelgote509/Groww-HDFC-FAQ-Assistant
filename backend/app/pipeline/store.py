"""ChromaDB wrapper for the ``hdfc_mf_faq`` collection.

Persists chunk vectors and metadata under ``settings.chroma_dir`` and exposes
reset / upsert / query / count helpers used by ingestion and retrieval.
"""
from __future__ import annotations

import logging
import threading
from typing import Any, Iterable

from ..config import settings

logger = logging.getLogger(__name__)

_client = None
_client_lock = threading.Lock()

# ChromaDB's embedded Rust bindings occasionally fail on first use from a
# threadpool worker (e.g. "RustBindingsAPI has no attribute bindings" or a
# transient tenant error). These are safe to retry with a fresh client.
_INIT_ERROR_MARKERS = (
    "bindings",
    "could not connect to tenant",
    "tenant default_tenant",
    "chroma already exists",
)


def _looks_like_init_error(exc: Exception) -> bool:
    text = f"{type(exc).__name__}: {exc}".lower()
    return any(marker in text for marker in _INIT_ERROR_MARKERS)


def _reset_client() -> None:
    global _client
    with _client_lock:
        _client = None
        try:
            from chromadb.api.shared_system_client import SharedSystemClient

            SharedSystemClient.clear_system_cache()
        except Exception:  # pragma: no cover - best effort
            pass


def _retry_once(operation):
    """Run ``operation``; on a Chroma init hiccup, reset and retry once."""
    try:
        return operation()
    except Exception as exc:
        if not _looks_like_init_error(exc):
            raise
        logger.warning(
            "ChromaDB init hiccup (%s); recreating client and retrying",
            type(exc).__name__,
        )
        _reset_client()
        return operation()


def get_client():
    """Return a persistent ChromaDB client, creating it once (thread-safe)."""
    global _client
    if _client is None:
        with _client_lock:
            if _client is None:
                import chromadb
                from chromadb.config import Settings as ChromaSettings

                path = settings.chroma_dir
                path.mkdir(parents=True, exist_ok=True)
                logger.info("opening ChromaDB at %s", path)
                _client = chromadb.PersistentClient(
                    path=str(path),
                    settings=ChromaSettings(anonymized_telemetry=False),
                )
    return _client


def get_collection():
    """Get or create the configured collection (cosine distance)."""
    return _retry_once(
        lambda: get_client().get_or_create_collection(
            name=settings.chroma_collection,
            metadata={"hnsw:space": "cosine"},
        )
    )


def reset_collection():
    """Drop and recreate the collection. Used by idempotent ingestion."""

    def _reset():
        client = get_client()
        try:
            client.delete_collection(settings.chroma_collection)
            logger.info("deleted collection %s", settings.chroma_collection)
        except Exception:  # collection may not exist yet
            pass
        return client.get_or_create_collection(
            name=settings.chroma_collection,
            metadata={"hnsw:space": "cosine"},
        )

    return _retry_once(_reset)


def upsert(chunks: Iterable[Any], vectors: list[list[float]]) -> int:
    """Upsert chunks and their vectors. Returns the number written."""
    chunks = list(chunks)
    if not chunks:
        return 0
    if len(chunks) != len(vectors):
        raise ValueError(f"chunks/vectors length mismatch: {len(chunks)} vs {len(vectors)}")

    def _upsert():
        collection = get_collection()
        collection.upsert(
            ids=[chunk.chunk_id for chunk in chunks],
            documents=[chunk.text for chunk in chunks],
            embeddings=vectors,
            metadatas=[chunk.metadata for chunk in chunks],
        )
        return len(chunks)

    return _retry_once(_upsert)


def query(
    vector: list[float],
    k: int | None = None,
    where: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Top-k similarity search. Returns flat results with a ``score`` (1 - distance)."""
    k = k or settings.top_k

    def _query():
        collection = get_collection()
        return collection.query(
            query_embeddings=[vector],
            n_results=k,
            where=where,
            include=["documents", "metadatas", "distances"],
        )

    result = _retry_once(_query)

    ids = (result.get("ids") or [[]])[0]
    documents = (result.get("documents") or [[]])[0]
    metadatas = (result.get("metadatas") or [[]])[0]
    distances = (result.get("distances") or [[]])[0]

    hits: list[dict[str, Any]] = []
    for index, chunk_id in enumerate(ids):
        distance = float(distances[index]) if index < len(distances) else 1.0
        hits.append(
            {
                "id": chunk_id,
                "text": documents[index] if index < len(documents) else "",
                "metadata": metadatas[index] if index < len(metadatas) else {},
                "distance": distance,
                "score": 1.0 - distance,
            }
        )
    return hits


def count() -> int:
    """Return the number of stored chunks (0 if the store does not exist yet)."""
    if not settings.chroma_dir.exists():
        return 0
    try:
        return int(_retry_once(lambda: get_collection().count()))
    except Exception as exc:  # pragma: no cover - defensive
        logger.warning("could not read collection count: %s", exc)
        return 0
