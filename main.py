from __future__ import annotations

import asyncio
import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from src.config import env_int, load_environment
from src.graphs import run_telegram_digest
from src.models.factory import ModelConfig


load_environment()

APP_TIMEZONE = os.getenv("APP_TIMEZONE", "Europe/Kyiv")
DAYS_TO_ANALYZE = env_int("DAYS_TO_ANALYZE", 1)


def get_analysis_window() -> tuple[str, str, str]:
    today = datetime.now(ZoneInfo(APP_TIMEZONE)).date()
    start_date = today - timedelta(days=DAYS_TO_ANALYZE)
    end_date = today

    return today.isoformat(), start_date.isoformat(), end_date.isoformat()


def format_date_range(start_date: str, end_date: str) -> str:
    if DAYS_TO_ANALYZE == 1:
        return start_date

    return f"{start_date} to {end_date}"


async def main() -> None:
    model_config = ModelConfig.from_env()
    _, start_date, end_date = get_analysis_window()
    display_date = format_date_range(start_date, end_date)

    await run_telegram_digest(model_config, start_date, end_date, display_date)


if __name__ == "__main__":
    asyncio.run(main())
