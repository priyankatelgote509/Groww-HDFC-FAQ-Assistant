"""Phase 3 tests: embedding wrapper (model is faked to keep tests fast)."""
from __future__ import annotations

from app.pipeline import embedder


class FakeVector:
    def __init__(self, values: list[float]) -> None:
        self._values = values

    def tolist(self) -> list[float]:
        return self._values


class FakeModel:
    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def encode(self, texts, **_kwargs):
        self.calls.append(list(texts))
        return [FakeVector([float(len(text)), 1.0, 2.0]) for text in texts]


def test_embed_texts_empty() -> None:
    assert embedder.embed_texts([]) == []


def test_embed_texts_batches_and_returns_vectors(monkeypatch) -> None:
    model = FakeModel()
    monkeypatch.setattr(embedder, "_model", model)

    vectors = embedder.embed_texts(["a", "bbb"])

    assert vectors == [[1.0, 1.0, 2.0], [3.0, 1.0, 2.0]]
    assert model.calls == [["a", "bbb"]]


def test_embed_query_uses_same_model(monkeypatch) -> None:
    model = FakeModel()
    monkeypatch.setattr(embedder, "_model", model)

    vector = embedder.embed_query("abcd")

    assert vector == [4.0, 1.0, 2.0]
    assert model.calls == [["abcd"]]


def test_get_model_is_cached(monkeypatch) -> None:
    model = FakeModel()
    monkeypatch.setattr(embedder, "_model", model)
    assert embedder.get_model() is model
    assert embedder.get_model() is model
