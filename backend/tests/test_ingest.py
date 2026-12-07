"""Phase 3 tests: ingestion orchestration and manifest (external calls faked)."""
from __future__ import annotations

import json

import pytest

import scripts.ingest as ingest
from app.pipeline.chunker import Chunk
from app.pipeline.loader import Document


def test_run_ingest_writes_manifest(monkeypatch, tmp_path) -> None:
    document = Document(
        url="https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
        title="HDFC Large Cap Fund Direct Growth",
        fetched_at="2026-12-06T10:00:00+00:00",
        text="Expense ratio: 1.0%",
        scheme="HDFC Large Cap Fund",
    )
    chunk = Chunk(
        chunk_id="c1",
        text="HDFC Large Cap Fund Direct Growth › Expense ratio\nExpense ratio: 1.0%",
        metadata={"source_url": document.url, "section": "Expense ratio"},
    )
    manifest_path = tmp_path / "ingest_manifest.json"

    monkeypatch.setattr(ingest, "load_corpus", lambda: ([document], []))
    monkeypatch.setattr(ingest, "chunk_documents", lambda _docs: [chunk])
    monkeypatch.setattr(ingest, "embed_texts", lambda _texts: [[0.1, 0.2, 0.3]])
    monkeypatch.setattr(ingest, "reset_collection", lambda: None)
    monkeypatch.setattr(ingest, "upsert", lambda chunks, _vectors: len(chunks))
    monkeypatch.setattr(ingest, "count", lambda: 1)
    monkeypatch.setattr(ingest, "MANIFEST_PATH", manifest_path)

    manifest = ingest.run_ingest()

    assert manifest_path.exists()
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert data["documents_loaded"] == 1
    assert data["chunks"] == 1
    assert data["upserted"] == 1
    assert data["collection_count"] == 1
    assert data["fetched_at"] == document.fetched_at
    assert data["pages"][0]["url"] == document.url
    assert data["pages"][0]["chunks"] == 1
    assert manifest == data


def test_run_ingest_aborts_on_load_failure(monkeypatch) -> None:
    monkeypatch.setattr(
        ingest,
        "load_corpus",
        lambda: ([], [("https://groww.in/x", "boom")]),
    )

    with pytest.raises(RuntimeError):
        ingest.run_ingest()


def test_run_ingest_aborts_when_nothing_loaded(monkeypatch) -> None:
    monkeypatch.setattr(ingest, "load_corpus", lambda: ([], []))

    with pytest.raises(RuntimeError):
        ingest.run_ingest()
