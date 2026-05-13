from __future__ import annotations

from src.config import env_int
from src.models.factory import ModelConfig


def parse_telegram_digest_sources(value: str) -> list[str] | None:
    sources = [source.strip() for source in value.split(",") if source.strip()]
    if not sources or sources == ["all"]:
        return None

    return sources


def get_telegram_digest_page_size(model_config: ModelConfig) -> int:
    if model_config.provider == "ollama":
        return env_int("OLLAMA_DIGEST_PAGE_SIZE", env_int("DIGEST_PAGE_SIZE", 20))
    if model_config.provider == "groq":
        return env_int("GROQ_DIGEST_PAGE_SIZE", env_int("DIGEST_PAGE_SIZE", 30))

    return env_int("DIGEST_PAGE_SIZE", 100)


def get_telegram_digest_max_pages(model_config: ModelConfig) -> int:
    if model_config.provider == "ollama":
        return env_int("OLLAMA_DIGEST_MAX_PAGES", env_int("DIGEST_MAX_PAGES", 10))
    if model_config.provider == "groq":
        return env_int("GROQ_DIGEST_MAX_PAGES", env_int("DIGEST_MAX_PAGES", 30))

    return env_int("DIGEST_MAX_PAGES", 20)
