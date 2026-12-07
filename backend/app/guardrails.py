"""Pre-retrieval guardrails (Phase 6).

Classifies a message into one intent *before* retrieval/generation, so refusals
never depend on the LLM behaving. PII is detected first and the message body is
never logged or stored.
"""
from __future__ import annotations

import re
from enum import Enum


class Intent(str, Enum):
    FACT = "fact"
    REFUSAL = "refusal"
    PERFORMANCE = "performance"
    PII_BLOCK = "pii_block"
    OUT_OF_SCOPE = "out_of_scope"
    GREETING = "greeting"


# --- PII -------------------------------------------------------------------

_PII_PATTERNS = (
    # PAN: five letters, four digits, one letter.
    re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b", re.IGNORECASE),
    # Aadhaar: 12 digits, optionally grouped 4-4-4.
    re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b"),
    # Indian mobile number (10 digits starting 6-9, optional +91).
    re.compile(r"(?<!\d)(?:\+?91[\s-]?)?[6-9]\d{9}(?!\d)"),
    re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b"),
)

_PII_KEYWORDS = re.compile(
    r"\b(?:otp|one[-\s]?time\s+password|account\s*(?:number|no)|"
    r"a/c\s*(?:number|no)|bank\s+account|ifsc|cvv|debit\s+card|credit\s+card|"
    r"upi\s+id|folio\s*(?:number|no)|aadhaar|aadhar|pan\s+card)\b",
    re.IGNORECASE,
)


# --- Advice ----------------------------------------------------------------

_ADVICE_PATTERNS = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\bshould\s+(?:i|we|one)\s+(?:buy|sell|hold|invest|switch|redeem|exit|stay|continue)\b",
        r"\b(?:is|are)\s+(?:it|this|that|these|they|the\s+fund)\s+(?:a\s+)?(?:good|bad|safe|risky|better|best|worth)\b",
        r"\b(?:good|bad|safe|better|best|worthy)\s+(?:fund|scheme|investment|option|bet)\b",
        r"\b(?:which|what)\s+(?:fund|scheme)\s+should\s+(?:i|we)\b",
        r"\bwhere\s+should\s+(?:i|we)\s+invest\b",
        r"\bwill\b[^.?!]{0,40}\b(?:go\s+up|rise|increase|fall|drop|crash|double)\b",
        r"\b(?:recommend|suggest|advice|advise)\b",
        r"\b(?:review|rebalance)\s+my\s+portfolio\b",
        r"\bis\s+it\s+(?:safe|risky|worth)\s+to\s+invest\b",
    )
)


# --- Performance -----------------------------------------------------------

_PERFORMANCE_PATTERNS = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\breturns?\b",
        r"\bcagr\b",
        r"\bxirr\b",
        r"\bannuali[sz]ed\s+return\b",
        r"\bprofit\b",
        r"\bearnings?\b",
        r"\bperformance\b",
        r"\bhow\s+much\s+(?:will|would|can|could)\s+(?:i|we)\s+(?:earn|make|get|gain)\b",
        r"\bcompare\s+(?:returns?|performance)\b",
        r"\b(?:1|3|5|10)[-\s]?year\s+(?:return|performance)\b",
    )
)


# --- Scope -----------------------------------------------------------------

# AMCs / brands that are not in the approved five-page corpus.
_OTHER_AMCS = (
    "sbi",
    "icici",
    "axis",
    "kotak",
    "nippon",
    "mirae",
    "parag parikh",
    "dsp",
    "aditya birla",
    "tata",
    "franklin",
    "uti",
    "idfc",
    "quant",
    "motilal oswal",
    "edelweiss",
    "hsbc",
    "bandhan",
    "canara robeco",
    "invesco",
    "l&t",
    "pgim",
    "baroda",
    "navi",
    "zerodha",
    "bajaj",
    "shriram",
    "whiteoak",
    "360 one",
)

_APPROVED_SCHEME_KEYWORDS = (
    "large cap",
    "flexi cap",
    "equity fund",
    "elss",
    "tax saver",
    "mid cap",
    "mutual fund",
    "amc",
    "asset management",
)

_HDFC_FUND_RE = re.compile(r"\bhdfc\b[^?.!,;]*\bfund\b", re.IGNORECASE)


# --- Greeting / meta -------------------------------------------------------

_GREETING_RE = re.compile(
    r"^\s*(?:hi+|hello+|hey+|namaste|greetings|"
    r"good\s+(?:morning|afternoon|evening))\b[\s!.,?]*$",
    re.IGNORECASE,
)

_META_RE = re.compile(
    r"^\s*(?:what\s+can\s+you\s+do|what\s+do\s+you\s+do|who\s+are\s+you|"
    r"what\s+is\s+this(?:\s+(?:app|assistant|chatbot))?|"
    r"how\s+does\s+this\s+work|what\s+questions\s+can\s+i\s+ask|"
    r"what\s+can\s+i\s+ask|show(?:\s+me)?\s+examples?|"
    r"give(?:\s+me)?\s+examples?|"
    r"how\s+(?:do|can)\s+i\s+use\s+(?:this|you)|help)"
    r"\s*[?.!]*$",
    re.IGNORECASE,
)


def _has_pii(message: str) -> bool:
    if any(pattern.search(message) for pattern in _PII_PATTERNS):
        return True
    return bool(_PII_KEYWORDS.search(message))


def _is_advice(message: str) -> bool:
    return any(pattern.search(message) for pattern in _ADVICE_PATTERNS)


def _is_performance(message: str) -> bool:
    # "Total Return Index" is a benchmark name, not a performance question.
    text = re.sub(r"total\s+return\s+index", " ", message, flags=re.IGNORECASE)
    return any(pattern.search(text) for pattern in _PERFORMANCE_PATTERNS)


def _is_out_of_scope(message: str) -> bool:
    lower = message.lower()
    for amc in _OTHER_AMCS:
        if re.search(rf"\b{re.escape(amc)}\b", lower):
            return True

    match = _HDFC_FUND_RE.search(message)
    if match:
        phrase = match.group(0).lower()
        if not any(keyword in phrase for keyword in _APPROVED_SCHEME_KEYWORDS):
            if not any(keyword in lower for keyword in _APPROVED_SCHEME_KEYWORDS):
                return True
    return False


def _is_greeting_or_meta(message: str) -> bool:
    return bool(_GREETING_RE.match(message) or _META_RE.match(message))


def classify(message: str) -> Intent:
    """Classify a user message into a pre-retrieval intent."""
    text = (message or "").strip()
    if not text:
        return Intent.GREETING
    if _has_pii(text):
        return Intent.PII_BLOCK
    if _is_advice(text):
        return Intent.REFUSAL
    if _is_out_of_scope(text):
        return Intent.OUT_OF_SCOPE
    if _is_performance(text):
        return Intent.PERFORMANCE
    if _is_greeting_or_meta(text):
        return Intent.GREETING
    return Intent.FACT
