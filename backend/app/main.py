"""FastAPI entrypoint for the Groww HDFC Mutual Fund FAQ assistant.

Phase 7: ``POST /chat`` (guarded RAG), ``GET /welcome``, and a hardened
``GET /health`` that reports ChromaDB readiness plus ingestion-manifest
freshness. Message bodies are never logged.
"""
from __future__ import annotations

import json
import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .chat_service import answer_message
from .config import CORPUS, PROJECT_ROOT, settings
from .schemas import ChatRequest, ChatResponse, HealthResponse, WelcomeResponse
from .templates import DISCLAIMER, WELCOME_EXAMPLES, WELCOME_LINE

logger = logging.getLogger(__name__)


def _configure_logging() -> None:
    """Show ``app.*`` logs under uvicorn (which configures only its own)."""
    app_logger = logging.getLogger("app")
    if app_logger.handlers:
        return
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
    app_logger.addHandler(handler)
    app_logger.setLevel(logging.INFO)


def _warmup(attempts: int = 2) -> None:
    """Load the embedding model and open the collection before first traffic.

    Runs off the event loop; retries once because a cold Windows start can
    fail to load native libraries while antivirus/indexing holds the files.
    """
    from time import sleep

    for attempt in range(1, attempts + 1):
        try:
            from .pipeline.embedder import embed_query
            from .pipeline.store import count

            embed_query("warmup")
            total = count()
            logger.info("warmup complete: collection_count=%s", total)
            return
        except Exception as exc:  # noqa: BLE001 - warm-up must never crash startup
            logger.warning(
                "warmup attempt %d/%d failed: %s",
                attempt,
                attempts,
                type(exc).__name__,
                exc_info=True,
            )
            if attempt < attempts:
                sleep(2)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Start the warm-up in the background so the first chat is fast."""
    _configure_logging()
    if settings.warmup_on_start:
        threading.Thread(target=_warmup, name="warmup", daemon=True).start()
    yield


app = FastAPI(
    title="Groww HDFC Mutual Fund FAQ Assistant",
    version="0.1.0",
    description="Facts-only FAQ assistant for HDFC Mutual Fund schemes (demo).",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/", tags=["meta"])
def root() -> dict[str, str]:
    """Minimal service banner."""
    return {
        "name": "Groww HDFC Mutual Fund FAQ Assistant",
        "docs": "/docs",
        "health": "/health",
        "welcome": "/welcome",
        "chat": "/chat",
    }


@app.get("/welcome", response_model=WelcomeResponse, tags=["chat"])
def welcome() -> WelcomeResponse:
    """Welcome line, three example questions, and the disclaimer."""
    return WelcomeResponse(
        welcome=WELCOME_LINE,
        examples=list(WELCOME_EXAMPLES),
        disclaimer=DISCLAIMER,
    )


@app.post("/chat", response_model=ChatResponse, tags=["chat"])
def chat(request: ChatRequest) -> ChatResponse:
    """Answer a question through guardrails → retrieval → generation → builder."""
    outcome = answer_message(request.message)
    # Structured log only: intent, type, latency, top score, fallback flag.
    # Never log the message body (privacy).
    logger.info(
        "chat stage=response intent=%s type=%s latency_ms=%.1f top_score=%s fallback=%s",
        outcome.intent.value,
        outcome.response.type,
        outcome.latency_ms,
        f"{outcome.top_score:.3f}" if outcome.top_score is not None else "n/a",
        outcome.used_fallback,
    )
    return outcome.response


@app.get("/health", response_model=HealthResponse, tags=["meta"])
def health() -> HealthResponse:
    """Liveness plus vector-store readiness and manifest freshness."""
    count = _collection_count()
    manifest = _manifest_info()
    return HealthResponse(
        status="ok",
        collection_ready=count > 0,
        corpus_count=len(CORPUS),
        collection_count=count,
        fetched_at=manifest.get("fetched_at"),
        manifest_generated_at=manifest.get("generated_at"),
    )


def _collection_count() -> int:
    """Number of stored chunks (0 when the store is missing/unreadable)."""
    try:
        from .pipeline.store import count

        return int(count())
    except Exception:  # chromadb unavailable or store unreadable
        return 0


def _manifest_info() -> dict:
    """Read the ingestion manifest if present; never raise."""
    path = PROJECT_ROOT / "ingest_manifest.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}
