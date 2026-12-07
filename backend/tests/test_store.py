"""Phase 3 tests: ChromaDB wrapper using an ephemeral client."""
from __future__ import annotations

from dataclasses import dataclass

import pytest

chromadb = pytest.importorskip("chromadb")

from app.pipeline import store  # noqa: E402


@dataclass
class FakeChunk:
    chunk_id: str
    text: str
    metadata: dict


@pytest.fixture
def seeded_store(monkeypatch, tmp_path):
    # Use an in-memory client and a real temp path so count() sees the store.
    monkeypatch.setattr(store, "_client", chromadb.EphemeralClient())
    monkeypatch.setattr(store.settings, "chroma_path", str(tmp_path))
    monkeypatch.setattr(store.settings, "chroma_collection", "test_hdfc_mf_faq")
    store.reset_collection()
    return store


CHUNKS = [
    FakeChunk("c1", "Expense ratio: 1.0%", {"section": "Expense ratio"}),
    FakeChunk("c2", "Exit load: Nil", {"section": "Exit load"}),
]
VECTORS = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]]


def test_reset_collection_starts_empty(seeded_store) -> None:
    assert seeded_store.count() == 0


def test_upsert_and_count(seeded_store) -> None:
    written = seeded_store.upsert(CHUNKS, VECTORS)
    assert written == 2
    assert seeded_store.count() == 2


def test_upsert_is_idempotent_for_same_ids(seeded_store) -> None:
    seeded_store.upsert(CHUNKS, VECTORS)
    seeded_store.upsert(CHUNKS, VECTORS)
    assert seeded_store.count() == 2


def test_query_returns_best_match(seeded_store) -> None:
    seeded_store.upsert(CHUNKS, VECTORS)

    hits = seeded_store.query([1.0, 0.0, 0.0], k=1)

    assert len(hits) == 1
    assert hits[0]["id"] == "c1"
    assert hits[0]["text"] == "Expense ratio: 1.0%"
    assert hits[0]["metadata"]["section"] == "Expense ratio"
    assert hits[0]["score"] > 0.99


def test_upsert_rejects_length_mismatch(seeded_store) -> None:
    with pytest.raises(ValueError):
        seeded_store.upsert(CHUNKS, VECTORS[:1])


def test_query_respects_where_filter(seeded_store) -> None:
    seeded_store.upsert(CHUNKS, VECTORS)

    hits = seeded_store.query([1.0, 0.0, 0.0], k=2, where={"section": "Exit load"})

    assert len(hits) == 1
    assert hits[0]["id"] == "c2"


def test_retry_once_retries_chroma_init_errors(monkeypatch) -> None:
    calls = {"count": 0}

    def operation():
        calls["count"] += 1
        if calls["count"] == 1:
            raise AttributeError("RustBindingsAPI object has no attribute 'bindings'")
        return "ok"

    monkeypatch.setattr(store, "_reset_client", lambda: None)

    assert store._retry_once(operation) == "ok"
    assert calls["count"] == 2


def test_retry_once_does_not_retry_other_errors(monkeypatch) -> None:
    calls = {"count": 0}

    def operation():
        calls["count"] += 1
        raise ValueError("boom")

    monkeypatch.setattr(store, "_reset_client", lambda: None)

    with pytest.raises(ValueError):
        store._retry_once(operation)
    assert calls["count"] == 1
