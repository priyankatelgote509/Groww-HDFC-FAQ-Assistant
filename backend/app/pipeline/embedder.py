"""Stage 3 — Embedding.

Loads ``all-MiniLM-L6-v2`` once (module-level cache) and exposes batched
document embedding plus single-query embedding using the **same** model.
"""
from __future__ import annotations

import logging
import threading
from typing import Sequence

from ..config import settings

logger = logging.getLogger(__name__)

_model = None
_model_lock = threading.Lock()


def get_model():
    """Load and cache the sentence-transformers model (thread-safe)."""
    global _model
    if _model is None:
        with _model_lock:
            if _model is None:
                from sentence_transformers import SentenceTransformer

                logger.info("loading embedding model: %s", settings.embedding_model)
                _model = SentenceTransformer(settings.embedding_model)
    return _model


def embed_texts(texts: Sequence[str], batch_size: int = 32) -> list[list[float]]:
    """Embed a batch of texts into normalized vectors."""
    if not texts:
        return []

    model = get_model()
    vectors = model.encode(
        list(texts),
        batch_size=batch_size,
        show_progress_bar=False,
        normalize_embeddings=True,
        convert_to_numpy=True,
    )
    return [vector.tolist() for vector in vectors]


def embed_query(text: str) -> list[float]:
    """Embed a single query with the same model used for the corpus."""
    vectors = embed_texts([text])
    return vectors[0]
