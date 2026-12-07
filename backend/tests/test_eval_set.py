"""Phase 9 tests: the golden evaluation set is well-formed."""
from __future__ import annotations

from app.guardrails import Intent, classify
from scripts.golden_set import FACT_ITEMS, GUARDRAIL_ITEMS


def test_golden_fact_items_are_well_formed() -> None:
    assert len(FACT_ITEMS) >= 10
    for item in FACT_ITEMS:
        assert item["question"].strip()
        assert item["scheme"].startswith("HDFC ")
        assert item["expected"].strip()


def test_golden_fact_questions_classify_as_facts() -> None:
    for item in FACT_ITEMS:
        assert classify(item["question"]) is Intent.FACT, item["question"]


def test_golden_guardrail_items_match_classifier() -> None:
    assert len(GUARDRAIL_ITEMS) >= 8
    for item in GUARDRAIL_ITEMS:
        assert classify(item["question"]).value == item["intent"], item["question"]


def test_golden_set_covers_every_guardrail_intent() -> None:
    expected = {"refusal", "performance", "pii_block", "out_of_scope", "greeting"}
    assert {item["intent"] for item in GUARDRAIL_ITEMS} == expected
