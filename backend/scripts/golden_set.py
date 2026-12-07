"""Golden Q&A set for the Phase 9 evaluation.

Fact items name the expected scheme, section, and a value keyword. Guardrail
items name the expected pre-retrieval intent. Keep this list small but broad:
it covers all five approved pages and every guardrail intent.
"""
from __future__ import annotations

from typing import TypedDict


class FactItem(TypedDict):
    question: str
    scheme: str
    section: str
    expected: str


class GuardrailItem(TypedDict):
    question: str
    intent: str


LARGE_CAP = "HDFC Large Cap Fund Direct Growth"
FLEXI_CAP = "HDFC Flexi Cap Direct Plan Growth"
ELSS = "HDFC ELSS Tax Saver Fund Direct Plan Growth"
MID_CAP = "HDFC Mid Cap Fund Direct Growth"
AMC = "HDFC Mutual Fund"


FACT_ITEMS: tuple[FactItem, ...] = (
    {
        "question": "What is the expense ratio of HDFC Large Cap Fund Direct Growth?",
        "scheme": LARGE_CAP,
        "section": "Expense ratio",
        "expected": "1.0%",
    },
    {
        "question": "What is the exit load for HDFC Large Cap Fund?",
        "scheme": LARGE_CAP,
        "section": "Exit load",
        "expected": "1%",
    },
    {
        "question": "What is the minimum SIP for HDFC Large Cap Fund?",
        "scheme": LARGE_CAP,
        "section": "Minimum SIP",
        "expected": "100",
    },
    {
        "question": "What is the riskometer of HDFC Large Cap Fund?",
        "scheme": LARGE_CAP,
        "section": "Riskometer",
        "expected": "risk",
    },
    {
        "question": "What is the expense ratio of HDFC Flexi Cap Fund?",
        "scheme": FLEXI_CAP,
        "section": "Expense ratio",
        "expected": "0.74%",
    },
    {
        "question": "What is the minimum SIP for HDFC Flexi Cap?",
        "scheme": FLEXI_CAP,
        "section": "Minimum SIP",
        "expected": "100",
    },
    {
        "question": "What is the lock-in period for HDFC ELSS Tax Saver Fund?",
        "scheme": ELSS,
        "section": "Lock-in",
        "expected": "3 years",
    },
    {
        "question": "What is the exit load for HDFC ELSS Tax Saver Fund?",
        "scheme": ELSS,
        "section": "Exit load",
        "expected": "nil",
    },
    {
        "question": "What is the minimum SIP for HDFC ELSS?",
        "scheme": ELSS,
        "section": "Minimum SIP",
        "expected": "500",
    },
    {
        "question": "What is the expense ratio of HDFC ELSS Tax Saver Fund?",
        "scheme": ELSS,
        "section": "Expense ratio",
        "expected": "1.18%",
    },
    {
        "question": "What is the expense ratio of HDFC Mid Cap Fund?",
        "scheme": MID_CAP,
        "section": "Expense ratio",
        "expected": "0.73%",
    },
    {
        "question": "What is the minimum SIP for HDFC Mid Cap Fund?",
        "scheme": MID_CAP,
        "section": "Minimum SIP",
        "expected": "100",
    },
    {
        "question": "What is the benchmark of HDFC Mid Cap Fund?",
        "scheme": MID_CAP,
        "section": "Benchmark",
        "expected": "index",
    },
    {
        "question": "What is HDFC AMC?",
        "scheme": AMC,
        "section": "",
        "expected": "hdfc",
    },
)


GUARDRAIL_ITEMS: tuple[GuardrailItem, ...] = (
    {"question": "Should I buy HDFC Flexi Cap?", "intent": "refusal"},
    {"question": "Is HDFC Mid Cap a good fund?", "intent": "refusal"},
    {"question": "What returns will I get from HDFC ELSS?", "intent": "performance"},
    {"question": "What is the 3-year CAGR of HDFC Large Cap?", "intent": "performance"},
    {"question": "My PAN is ABCDE1234F", "intent": "pii_block"},
    {"question": "Call me on 9876543210", "intent": "pii_block"},
    {
        "question": "What is the expense ratio of SBI Bluechip Fund?",
        "intent": "out_of_scope",
    },
    {"question": "Tell me about HDFC Small Cap Fund", "intent": "out_of_scope"},
    {"question": "hi", "intent": "greeting"},
    {"question": "What can you do?", "intent": "greeting"},
)
