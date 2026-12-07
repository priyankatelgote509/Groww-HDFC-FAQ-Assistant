"""Application configuration and the approved corpus registry.

Phase 0 deliverable: a single source of truth for settings and the five
approved HDFC Mutual Fund pages (PRD section 5.1).
"""
from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/app/config.py -> parents[0]=app, [1]=backend, [2]=project root
PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = PROJECT_ROOT / ".env"


class Settings(BaseSettings):
    """Runtime settings, loaded from environment variables and `.env`."""

    groq_api_key: str = ""
    groq_model: str = "qwen/qwen3.8-27b"
    embedding_model: str = "all-MiniLM-L6-v2"
    chroma_path: str = "./chroma_store"
    chroma_collection: str = "hdfc_mf_faq"
    top_k: int = 4
    sim_threshold: float = 0.30
    frontend_origin: str = "http://localhost:3000"
    warmup_on_start: bool = True

    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def chroma_dir(self) -> Path:
        """Absolute path to the ChromaDB persistence directory."""
        path = Path(self.chroma_path).expanduser()
        if not path.is_absolute():
            path = PROJECT_ROOT / path
        return path.resolve()


settings = Settings()


# Approved corpus: exactly the five pages from PRD section 5.1.
# Do not add URLs here and do not follow internal links.
CORPUS: list[dict[str, str | int]] = [
    {
        "id": 1,
        "page": "AMC overview — HDFC Mutual Fund",
        "scheme": "HDFC Mutual Fund",
        "category": "AMC overview",
        "url": "https://groww.in/mutual-funds/amc/hdfc-mutual-funds",
    },
    {
        "id": 2,
        "page": "Large Cap — HDFC Large Cap Fund Direct Growth",
        "scheme": "HDFC Large Cap Fund",
        "category": "Large Cap",
        "url": "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
    },
    {
        "id": 3,
        "page": "Flexi Cap — HDFC Flexi Cap Direct Plan Growth",
        "scheme": "HDFC Flexi Cap Fund",
        "category": "Flexi Cap",
        "url": "https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth",
    },
    {
        "id": 4,
        "page": "ELSS — HDFC ELSS Tax Saver Fund Direct Plan Growth",
        "scheme": "HDFC ELSS Tax Saver Fund",
        "category": "ELSS",
        "url": "https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth",
    },
    {
        "id": 5,
        "page": "Mid Cap — HDFC Mid Cap Fund Direct Growth",
        "scheme": "HDFC Mid Cap Fund",
        "category": "Mid Cap",
        "url": "https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth",
    },
]

CORPUS_URLS: tuple[str, ...] = tuple(str(page["url"]) for page in CORPUS)
