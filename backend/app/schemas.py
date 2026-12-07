"""Pydantic request/response models shared by the API layer.

The full chat contract is defined here in Phase 0 so later phases can import a
stable shape (architecture.md sections 7.3 and 7.4).
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

ResponseType = Literal[
    "fact",
    "refusal",
    "performance",
    "pii_block",
    "out_of_scope",
    "greeting",
    "error",
]


class Citation(BaseModel):
    title: str
    url: str


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=1000)
    session_id: str | None = None

    @field_validator("message")
    @classmethod
    def _message_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("message must not be blank")
        return value


class ChatResponse(BaseModel):
    answer: str
    citation: Citation | None = None
    last_updated_from_sources: str | None = None
    type: ResponseType
    disclaimer: str = "Facts-only. No investment advice."


class WelcomeResponse(BaseModel):
    welcome: str
    examples: list[str]
    disclaimer: str = "Facts-only. No investment advice."


class HealthResponse(BaseModel):
    status: str
    collection_ready: bool
    corpus_count: int
    collection_count: int = 0
    fetched_at: str | None = None
    manifest_generated_at: str | None = None
