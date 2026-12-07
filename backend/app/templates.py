"""Fixed refusal / guidance templates (Phase 6).

Templates are deliberately link-free: the single link travels in the response's
``citation`` field so every response has a deterministic shape. Advice refusals
use an educational link; performance questions use the approved AMC page as the
stable, in-corpus stand-in for the official factsheet.
"""
from __future__ import annotations

DISCLAIMER = "Facts-only. No investment advice."

# Groww's mutual-fund education/overview page (educational link for advice refusals).
EDUCATION_URL = "https://groww.in/mutual-funds"
EDUCATION_TITLE = "Groww — Mutual Funds"

# Approved AMC overview page, used as the factsheet destination for performance
# questions. Swap for an AMC-hosted factsheet URL if one is approved later.
FACTSHEET_URL = "https://groww.in/mutual-funds/amc/hdfc-mutual-funds"
FACTSHEET_TITLE = "HDFC Mutual Fund — scheme information"

NOT_FOUND_ANSWER = "That information is not available in the approved sources."

ADVICE_ANSWER = (
    "I can only share factual scheme information and can't give investment "
    "advice or recommendations. For general mutual-fund education, see the "
    "linked Groww page."
)

PERFORMANCE_ANSWER = (
    "I can't compute or compare returns or predict future performance. For "
    "official scheme details, see the linked HDFC Mutual Fund page."
)

PII_ANSWER = (
    "Please don't share PAN, Aadhaar, account numbers, OTPs, emails, or phone "
    "numbers. I can't accept or store personal data, but I can answer factual "
    "questions about the approved HDFC schemes."
)

OUT_OF_SCOPE_ANSWER = (
    "That information is not available in the approved sources. I can answer "
    "factual questions about HDFC Large Cap, Flexi Cap, ELSS Tax Saver, and Mid "
    "Cap funds, plus the HDFC AMC overview."
)

GREETING_ANSWER = (
    "Hi! I'm a facts-only assistant for five approved HDFC Mutual Fund pages. "
    "Ask me about expense ratios, exit loads, minimum SIPs, lock-in periods, "
    "riskometers, or benchmarks for the approved HDFC schemes."
)

# PRD §8.1 — three clickable example questions for the welcome state.
WELCOME_EXAMPLES: tuple[str, ...] = (
    "What is the expense ratio of HDFC Large Cap Fund Direct Growth?",
    "What is the lock-in period for HDFC ELSS Tax Saver Fund?",
    "How do I download my capital-gains statement?",
)

WELCOME_LINE = (
    "Ask facts-only questions about HDFC Mutual Fund schemes on Groww."
)

ERROR_ANSWER = (
    "Something went wrong while processing your question. Please try again."
)
