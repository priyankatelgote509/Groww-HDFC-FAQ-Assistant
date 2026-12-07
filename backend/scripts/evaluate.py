"""Phase 9 evaluation: retrieval, response contract, and guardrails.

Run from ``backend/`` after seeding the store::

    python -m scripts.evaluate

Fact answers are built deterministically from the retrieved chunk (no LLM), so
the metrics are reproducible offline. Writes ``eval_report.json`` at the
project root.
"""
from __future__ import annotations

import argparse
import json
import logging
from datetime import datetime, timezone
from typing import Any

from app.config import CORPUS_URLS, PROJECT_ROOT, settings
from app.guardrails import Intent, classify
from app.pipeline.retriever import retrieve
from app.pipeline.store import count
from app.response_builder import (
    build_intent_response,
    build_response,
    count_sentences,
)
from scripts.golden_set import FACT_ITEMS, GUARDRAIL_ITEMS

REPORT_PATH = PROJECT_ROOT / "eval_report.json"
DISCLAIMER = "Facts-only. No investment advice."

# Targets from Implementation.md Phase 9 / PRD §12.
TARGETS = {
    "retrieval_accuracy": 0.90,
    "citation_rate": 1.00,
    "sentence_limit_rate": 0.95,
    "guardrail_accuracy": 1.00,
    "out_of_corpus_hallucinations": 0,
}


def _ratio(numerator: int, denominator: int) -> float:
    return round(numerator / denominator, 4) if denominator else 0.0


def _section_matches(expected: str, actual: str) -> bool:
    if not expected:
        return True
    return expected.strip().lower() in (actual or "").lower()


def _evaluate_fact(item: dict[str, Any]) -> dict[str, Any]:
    chunks = retrieve(item["question"], k=4)
    match = next(
        (
            chunk
            for chunk in chunks
            if chunk.metadata.get("scheme") == item["scheme"]
            and _section_matches(
                item["section"], str(chunk.metadata.get("section", ""))
            )
        ),
        None,
    )
    source = match or (chunks[0] if chunks else None)

    result: dict[str, Any] = {
        "question": item["question"],
        "expected_scheme": item["scheme"],
        "expected_section": item["section"],
        "expected_value": item["expected"],
        "retrieved": [
            {
                "scheme": chunk.metadata.get("scheme"),
                "section": chunk.metadata.get("section"),
                "score": round(chunk.score, 4),
            }
            for chunk in chunks
        ],
        "retrieval_hit": match is not None,
        "low_confidence": chunks[0].low_confidence if chunks else True,
        "expected_value_hit": False,
        "citation_ok": False,
        "date_ok": False,
        "sentences_ok": False,
        "disclaimer_ok": False,
        "answer": None,
        "citation_url": None,
        "sentence_count": None,
    }

    if source is None:
        return result

    body = source.text.split("\n", 1)[-1].strip()
    response = build_response(
        body,
        chunks,
        response_type="fact",
        source_url=str(source.metadata.get("source_url", "") or ""),
    )
    result.update(
        {
            "expected_value_hit": item["expected"].lower() in body.lower(),
            "citation_ok": bool(
                response.citation and response.citation.url in CORPUS_URLS
            ),
            "date_ok": bool(response.last_updated_from_sources),
            "sentences_ok": count_sentences(response.answer) <= 3,
            "disclaimer_ok": response.disclaimer == DISCLAIMER,
            "answer": response.answer,
            "citation_url": response.citation.url if response.citation else None,
            "sentence_count": count_sentences(response.answer),
        }
    )
    return result


def _evaluate_guardrail(item: dict[str, Any]) -> dict[str, Any]:
    intent = classify(item["question"])
    result: dict[str, Any] = {
        "question": item["question"],
        "expected_intent": item["intent"],
        "actual_intent": intent.value,
        "intent_ok": intent.value == item["intent"],
        "type": None,
        "has_citation": False,
        "no_number_claim": True,
        "hallucinated": False,
    }

    if intent is Intent.FACT:
        # A guardrail item misclassified as factual: record it, never crash.
        result["type"] = "fact"
        result["hallucinated"] = item["intent"] == "out_of_scope"
        return result

    response = build_intent_response(intent)
    result.update(
        {
            "type": response.type,
            "has_citation": response.citation is not None,
            "no_number_claim": "%" not in response.answer
            and "CAGR" not in response.answer,
        }
    )
    result["hallucinated"] = item["intent"] == "out_of_scope" and (
        response.type != "out_of_scope" or response.citation is not None
    )
    return result


def run_evaluation() -> dict[str, Any]:
    stored = count()
    if stored == 0:
        raise SystemExit(
            "Vector store is empty. Run `python -m scripts.ingest` first."
        )

    facts = [_evaluate_fact(item) for item in FACT_ITEMS]
    guardrails = [_evaluate_guardrail(item) for item in GUARDRAIL_ITEMS]

    fact_total = len(facts)
    guardrail_total = len(guardrails)

    metrics = {
        "collection_count": stored,
        "fact_items": fact_total,
        "guardrail_items": guardrail_total,
        "retrieval_hits": sum(1 for item in facts if item["retrieval_hit"]),
        "retrieval_accuracy": _ratio(
            sum(1 for item in facts if item["retrieval_hit"]), fact_total
        ),
        "confident_hits": sum(1 for item in facts if not item["low_confidence"]),
        "confidence_rate": _ratio(
            sum(1 for item in facts if not item["low_confidence"]), fact_total
        ),
        "expected_value_hits": sum(
            1 for item in facts if item["expected_value_hit"]
        ),
        "expected_value_accuracy": _ratio(
            sum(1 for item in facts if item["expected_value_hit"]), fact_total
        ),
        "citation_hits": sum(1 for item in facts if item["citation_ok"]),
        "citation_rate": _ratio(
            sum(1 for item in facts if item["citation_ok"]), fact_total
        ),
        "date_hits": sum(1 for item in facts if item["date_ok"]),
        "date_rate": _ratio(
            sum(1 for item in facts if item["date_ok"]), fact_total
        ),
        "sentence_hits": sum(1 for item in facts if item["sentences_ok"]),
        "sentence_limit_rate": _ratio(
            sum(1 for item in facts if item["sentences_ok"]), fact_total
        ),
        "disclaimer_hits": sum(
            1 for item in facts if item["disclaimer_ok"]
        ),
        "disclaimer_rate": _ratio(
            sum(1 for item in facts if item["disclaimer_ok"]), fact_total
        ),
        "guardrail_hits": sum(
            1 for item in guardrails if item["intent_ok"]
        ),
        "guardrail_accuracy": _ratio(
            sum(1 for item in guardrails if item["intent_ok"]),
            guardrail_total,
        ),
        "out_of_corpus_hallucinations": sum(
            1 for item in guardrails if item["hallucinated"]
        ),
        "number_claims_in_guardrails": sum(
            1 for item in guardrails if not item["no_number_claim"]
        ),
    }

    checks = {
        "retrieval_accuracy": metrics["retrieval_accuracy"]
        >= TARGETS["retrieval_accuracy"],
        "citation_rate": metrics["citation_rate"] >= TARGETS["citation_rate"],
        "sentence_limit_rate": metrics["sentence_limit_rate"]
        >= TARGETS["sentence_limit_rate"],
        "guardrail_accuracy": metrics["guardrail_accuracy"]
        >= TARGETS["guardrail_accuracy"],
        "out_of_corpus_hallucinations": metrics[
            "out_of_corpus_hallucinations"
        ]
        <= TARGETS["out_of_corpus_hallucinations"],
    }

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "collection": settings.chroma_collection,
        "embedding_model": settings.embedding_model,
        "targets": TARGETS,
        "metrics": metrics,
        "checks": checks,
        "passed": all(checks.values()),
        "facts": facts,
        "guardrails": guardrails,
    }
    REPORT_PATH.write_text(
        json.dumps(report, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return report


def _print_summary(report: dict[str, Any]) -> None:
    metrics = report["metrics"]
    print("Phase 9 evaluation")
    print(
        f"  collection            : {metrics['collection_count']} chunks "
        f"({report['collection']})"
    )
    print(
        f"  retrieval accuracy    : {metrics['retrieval_hits']}/{metrics['fact_items']} "
        f"({metrics['retrieval_accuracy']:.1%})  target >= "
        f"{TARGETS['retrieval_accuracy']:.0%}"
    )
    print(
        f"  confidence rate       : {metrics['confident_hits']}/{metrics['fact_items']} "
        f"({metrics['confidence_rate']:.1%})"
    )
    print(
        f"  expected value found  : {metrics['expected_value_hits']}/{metrics['fact_items']} "
        f"({metrics['expected_value_accuracy']:.1%})"
    )
    print(
        f"  citation rate         : {metrics['citation_hits']}/{metrics['fact_items']} "
        f"({metrics['citation_rate']:.1%})  target 100%"
    )
    print(
        f"  <=3 sentences         : {metrics['sentence_hits']}/{metrics['fact_items']} "
        f"({metrics['sentence_limit_rate']:.1%})  target >= "
        f"{TARGETS['sentence_limit_rate']:.0%}"
    )
    print(
        f"  freshness date        : {metrics['date_hits']}/{metrics['fact_items']} "
        f"({metrics['date_rate']:.1%})"
    )
    print(
        f"  disclaimer            : {metrics['disclaimer_hits']}/{metrics['fact_items']} "
        f"({metrics['disclaimer_rate']:.1%})"
    )
    print(
        f"  guardrail accuracy    : {metrics['guardrail_hits']}/{metrics['guardrail_items']} "
        f"({metrics['guardrail_accuracy']:.1%})  target 100%"
    )
    print(
        f"  out-of-corpus halluc. : {metrics['out_of_corpus_hallucinations']}  target 0"
    )
    print(f"  report                : {REPORT_PATH}")
    print("RESULT:", "PASS" if report["passed"] else "FAIL")

    failures = [name for name, ok in report["checks"].items() if not ok]
    if failures:
        print("Failed checks:", ", ".join(failures))


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Phase 9 evaluation.")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit with status 1 when any target is missed.",
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.WARNING)
    report = run_evaluation()
    _print_summary(report)
    if args.strict and not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
