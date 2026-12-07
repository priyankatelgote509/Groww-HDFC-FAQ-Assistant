"""Phase 4 tests: scheme detection, filtering, and the confidence gate."""
from __future__ import annotations

from app.pipeline import retriever
from app.pipeline.retriever import detect_scheme, is_general_faq, retrieve


def _hit(scheme: str, section: str, score: float, text: str = "fact") -> dict:
    return {
        "id": "c1",
        "text": text,
        "metadata": {"scheme": scheme, "section": section},
        "distance": 1.0 - score,
        "score": score,
    }


def test_detect_scheme_variants() -> None:
    assert detect_scheme("expense ratio of HDFC Large Cap Fund") == retriever._LARGE_CAP
    assert detect_scheme("exit load for flexi cap") == retriever._FLEXI_CAP
    assert detect_scheme("ELSS lock-in") == retriever._ELSS
    assert detect_scheme("tax saver fund lock in") == retriever._ELSS
    assert detect_scheme("minimum sip mid cap") == retriever._MID_CAP
    assert detect_scheme("what is the expense ratio?") is None


def test_is_general_faq() -> None:
    assert is_general_faq("How to download capital gains statement?")
    assert is_general_faq("account statement download")
    assert is_general_faq("how to invest in mutual funds")
    assert not is_general_faq("expense ratio of HDFC Large Cap Fund")


def test_retrieve_uses_scheme_filter(monkeypatch) -> None:
    calls: list[dict] = []

    def fake_query(vector, k=None, where=None):
        calls.append({"vector": vector, "k": k, "where": where})
        return [_hit(retriever._LARGE_CAP, "Expense ratio", 0.93, "Expense ratio: 1.0%")]

    monkeypatch.setattr(retriever, "embed_query", lambda _q: [0.1, 0.2])
    monkeypatch.setattr(retriever, "store_query", fake_query)

    chunks = retrieve("expense ratio of HDFC Large Cap Fund")

    assert calls[0]["where"] == {"scheme": retriever._LARGE_CAP}
    assert calls[0]["k"] == 4
    assert len(chunks) == 1
    assert chunks[0].score == 0.93
    assert chunks[0].metadata["section"] == "Expense ratio"
    assert chunks[0].low_confidence is False


def test_retrieve_without_scheme_has_no_filter(monkeypatch) -> None:
    calls: list[dict] = []

    def fake_query(vector, k=None, where=None):
        calls.append({"where": where})
        return [_hit("HDFC Mutual Fund", "HDFC Mutual Fund", 0.6)]

    monkeypatch.setattr(retriever, "embed_query", lambda _q: [0.1])
    monkeypatch.setattr(retriever, "store_query", fake_query)

    retrieve("what is exit load?")

    assert calls[0]["where"] is None


def test_low_confidence_is_flagged(monkeypatch) -> None:
    monkeypatch.setattr(retriever, "embed_query", lambda _q: [0.1])
    monkeypatch.setattr(
        retriever,
        "store_query",
        lambda *_args, **_kwargs: [_hit("HDFC Mutual Fund", "HDFC Mutual Fund", 0.05)],
    )

    chunks = retrieve("what is the weather today?")

    assert chunks[0].low_confidence is True


def test_general_faq_is_not_flagged_low_confidence(monkeypatch) -> None:
    monkeypatch.setattr(retriever, "embed_query", lambda _q: [0.1])
    monkeypatch.setattr(
        retriever,
        "store_query",
        lambda *_args, **_kwargs: [_hit("HDFC Mutual Fund", "HDFC Mutual Fund", 0.05)],
    )

    chunks = retrieve("How to download capital gains statement?")

    assert chunks[0].low_confidence is False


def test_retrieve_falls_back_when_filter_is_empty(monkeypatch) -> None:
    calls: list[dict | None] = []

    def fake_query(_vector, k=None, where=None):
        calls.append(where)
        if where:
            return []
        return [_hit(retriever._MID_CAP, "Minimum SIP", 0.7)]

    monkeypatch.setattr(retriever, "embed_query", lambda _q: [0.1])
    monkeypatch.setattr(retriever, "store_query", fake_query)

    chunks = retrieve("minimum sip for HDFC Mid Cap Fund")

    assert calls == [{"scheme": retriever._MID_CAP}, None]
    assert len(chunks) == 1
    assert chunks[0].metadata["section"] == "Minimum SIP"


def test_retrieve_respects_k_override(monkeypatch) -> None:
    calls: list[int | None] = []

    def fake_query(_vector, k=None, where=None):
        calls.append(k)
        return [_hit("HDFC Mutual Fund", "HDFC Mutual Fund", 0.8)]

    monkeypatch.setattr(retriever, "embed_query", lambda _q: [0.1])
    monkeypatch.setattr(retriever, "store_query", fake_query)

    retrieve("exit load", k=2)

    assert calls[0] == 2


def test_retrieve_returns_empty_list_when_no_hits(monkeypatch) -> None:
    monkeypatch.setattr(retriever, "embed_query", lambda _q: [0.1])
    monkeypatch.setattr(retriever, "store_query", lambda *_args, **_kwargs: [])

    assert retrieve("expense ratio of HDFC Large Cap Fund") == []
