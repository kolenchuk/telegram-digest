from __future__ import annotations

import asyncio
import json
import os
import sys
from datetime import datetime, timedelta
from urllib import error, request
from zoneinfo import ZoneInfo

from src.config import env_int, load_environment, optional_env
from src.graphs import run_telegram_digest
from src.models.factory import ModelConfig


load_environment()

APP_TIMEZONE = os.getenv("APP_TIMEZONE", "Europe/Kyiv")
DAYS_TO_ANALYZE = env_int("DAYS_TO_ANALYZE", 1)
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
OLLAMA_MODEL = optional_env("OLLAMA_MODEL") or optional_env("LLM_MODEL") or "qwen2.5:14b-instruct-q8_0"


def get_analysis_window() -> tuple[str, str, str]:
    today = datetime.now(ZoneInfo(APP_TIMEZONE)).date()
    start_date = today - timedelta(days=DAYS_TO_ANALYZE)
    end_date = today

    return today.isoformat(), start_date.isoformat(), end_date.isoformat()


def format_date_range(start_date: str, end_date: str) -> str:
    if DAYS_TO_ANALYZE == 1:
        return start_date

    return f"{start_date} to {end_date}"


def ensure_ollama_available() -> None:
    req = request.Request(f"{OLLAMA_BASE_URL.rstrip('/')}/api/tags", method="GET")

    try:
        with request.urlopen(req, timeout=5) as response:
            json.loads(response.read().decode("utf-8"))
    except error.URLError as exc:
        raise ValueError(
            f"Ollama is not running at {OLLAMA_BASE_URL}. "
            "Start it in another terminal with: ollama serve"
        ) from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"Unexpected Ollama tags response from {OLLAMA_BASE_URL}") from exc


async def main() -> None:
    ensure_ollama_available()

    _, start_date, end_date = get_analysis_window()
    display_date = format_date_range(start_date, end_date)
    await run_telegram_digest(
        ModelConfig(
            provider="ollama",
            model=OLLAMA_MODEL,
        ),
        start_date,
        end_date,
        display_date,
    )


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
