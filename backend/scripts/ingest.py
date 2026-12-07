"""Offline ingestion: Loading -> Chunking -> Embedding -> ChromaDB seed.

Usage (from ``backend/``)::

    python -m scripts.ingest

Writes a manifest to ``<project root>/ingest_manifest.json``.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

from app.config import CORPUS, PROJECT_ROOT, settings
from app.pipeline.chunker import chunk_documents
from app.pipeline.embedder import embed_texts
from app.pipeline.loader import load_corpus
from app.pipeline.store import count, reset_collection, upsert

logger = logging.getLogger(__name__)

MANIFEST_PATH: Path = PROJECT_ROOT / "ingest_manifest.json"


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def run_ingest() -> dict:
    """Run the full ingestion pipeline and return the manifest."""
    logger.info("loading %d approved pages", len(CORPUS))
    documents, failures = load_corpus()
    if failures:
        details = "; ".join(f"{url}: {reason}" for url, reason in failures)
        raise RuntimeError(f"loading failed for {len(failures)} page(s): {details}")
    if not documents:
        raise RuntimeError("no documents loaded")

    chunks = chunk_documents(documents)
    if not chunks:
        raise RuntimeError("no chunks produced")

    logger.info("embedding %d chunks with %s", len(chunks), settings.embedding_model)
    vectors = embed_texts([chunk.text for chunk in chunks])

    logger.info("resetting collection %s", settings.chroma_collection)
    reset_collection()
    written = upsert(chunks, vectors)
    stored = count()

    fetched_at = max(document.fetched_at for document in documents)
    chunk_counts: dict[str, int] = {}
    for chunk in chunks:
        url = str(chunk.metadata["source_url"])
        chunk_counts[url] = chunk_counts.get(url, 0) + 1

    manifest = {
        "generated_at": _utc_now_iso(),
        "fetched_at": fetched_at,
        "collection": settings.chroma_collection,
        "embedding_model": settings.embedding_model,
        "chroma_path": str(settings.chroma_dir),
        "corpus_count": len(CORPUS),
        "documents_loaded": len(documents),
        "chunks": len(chunks),
        "upserted": written,
        "collection_count": stored,
        "failed_urls": [],
        "pages": [
            {
                "url": document.url,
                "title": document.title,
                "fetched_at": document.fetched_at,
                "chunks": chunk_counts.get(document.url, 0),
            }
            for document in documents
        ],
    }

    MANIFEST_PATH.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    logger.info("wrote manifest to %s", MANIFEST_PATH)
    return manifest


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    manifest = run_ingest()

    print("Ingestion complete")
    print(f"  pages loaded : {manifest['documents_loaded']}/{manifest['corpus_count']}")
    print(f"  chunks        : {manifest['chunks']}")
    print(f"  collection    : {manifest['collection']} ({manifest['collection_count']} stored)")
    print(f"  embedding     : {manifest['embedding_model']}")
    print(f"  fetched_at    : {manifest['fetched_at']}")
    print(f"  manifest      : {MANIFEST_PATH}")


if __name__ == "__main__":
    main()
