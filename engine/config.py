"""Centralized configuration for the Smart Blogging & Traffic Engine."""

import os
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

_ROOT_ENV = Path(__file__).resolve().parent.parent / ".env"
_LOCAL_ENV = Path(__file__).resolve().parent / ".env"


def _export_env_file(path: Path) -> None:
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        key = k.strip()
        val = v.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


_export_env_file(_LOCAL_ENV)
_export_env_file(_ROOT_ENV)


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env file."""

    model_config = SettingsConfigDict(
        env_file=(".env", str(_ROOT_ENV)), env_file_encoding="utf-8", extra="ignore"
    )

    # Domain & WordPress
    domain: str = "example.com"
    wp_url: str = "https://example.com"
    wp_username: str = "admin"
    wp_app_password: str = ""

    # LLM Settings (OpenAI-compatible)
    llm_api_key: str = ""
    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-4o-mini"
    llm_writer_model: str = "gpt-4o"
    llm_fallback_api_key: str = ""
    llm_fallback_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    llm_fallback_model: str = "gemini-3.5-flash-lite"
    embedding_model: str = "text-embedding-3-small"

    # Research APIs
    research_provider: str = "tavily"  # "tavily" or "brave"
    tavily_api_key: str = ""
    brave_api_key: str = ""

    # Media APIs
    pexels_api_key: str = ""
    unsplash_access_key: str = ""
    pixabay_api_key: str = ""
    openverse_api_key: str = ""

    # Vector Memory (Qdrant)
    qdrant_url: str = "http://localhost:6333"
    qdrant_collection: str = "published_articles"
    similarity_threshold: float = 0.84

    # IndexNow
    indexnow_key: str = ""

    # Social Distribution (Postiz) & Web Push (OneSignal)
    postiz_api_url: str = ""
    postiz_api_key: str = ""
    onesignal_app_id: str = ""
    onesignal_api_key: str = ""
    gsc_credentials_path: str = ""

    # Content & Publishing Guardrails
    niche_name: str = "AI Tools, Automation & Productivity"
    target_audience: str = "US, UK, Canada, Australia tech-savvy professionals"
    min_word_count: int = 1200
    daily_publish_limit: int = 15
    default_publish_status: str = "draft"  # "draft" or "publish"


settings = Settings()
