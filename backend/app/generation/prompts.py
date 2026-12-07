"""Fixed prompt templates for grounded generation (Phase 5).

Hard rules (architecture.md §8): use only the provided context, at most three
sentences, exactly one approved source URL, no advice, no return computation or
comparison, and append ``Last updated from sources: <date>``.
"""
from __future__ import annotations

from typing import Any, Sequence

# Bump only with care: prompts are part of the response contract.
SYSTEM_PROMPT = (
    "You are a facts-only assistant for HDFC Mutual Fund schemes on Groww. "
    "Follow these rules strictly:\n"
    "1. Use ONLY the provided context. Never add outside facts.\n"
    "2. Answer in at most three sentences.\n"
    "3. Include exactly one source URL, copied verbatim from the context metadata.\n"
    "4. Never give investment advice (buy/sell/hold) and never compute or compare returns.\n"
    "5. If the context does not contain the answer, say it is not in the approved sources.\n"
    "6. End with a line: Last updated from sources: <date>."
)

USER_PROMPT_TEMPLATE = """Question: {question}

Approved context (use only this):
{context}

Instructions:
- Answer using only the context above.
- At most three sentences.
- Include exactly one source URL from the context.
- Do not give advice or compute/compare returns.
- If the answer is not in the context, say "That information is not available in the approved sources."
- End with: Last updated from sources: {sources_date}
"""

NOT_FOUND_ANSWER = "That information is not available in the approved sources."


def format_context(chunks: Sequence[Any]) -> str:
    """Render retrieved chunks with the metadata the model must cite."""
    blocks: list[str] = []
    for index, chunk in enumerate(chunks, start=1):
        metadata = getattr(chunk, "metadata", {}) or {}
        text = (getattr(chunk, "text", "") or "").strip()
        blocks.append(
            f"[Source {index}]\n"
            f"Scheme: {metadata.get('scheme', 'unknown')}\n"
            f"Section: {metadata.get('section', 'unknown')}\n"
            f"URL: {metadata.get('source_url', '')}\n"
            f"Fetched at: {metadata.get('fetched_at', '')}\n"
            f"Text:\n{text}"
        )
    return "\n\n".join(blocks)


def build_user_prompt(
    question: str,
    chunks: Sequence[Any],
    sources_date: str,
) -> str:
    """Build the fixed user prompt with retrieved context injected."""
    return USER_PROMPT_TEMPLATE.format(
        question=question.strip(),
        context=format_context(chunks),
        sources_date=sources_date,
    )
