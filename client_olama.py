from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
from urllib import error, request
from zoneinfo import ZoneInfo
import asyncio
import json
import os
import sys

from src.config import MCPServerConfig, env_bool, env_int, load_environment, optional_env
from src.telegram_bot import TelegramBotClient


load_environment()

APP_TIMEZONE = os.getenv("APP_TIMEZONE", "Europe/Kyiv")
TELEGRAM_SOURCE = os.getenv("TELEGRAM_SOURCE", "all")
DAYS_TO_ANALYZE = env_int("DAYS_TO_ANALYZE", 1)
MAX_MESSAGES = env_int("MAX_MESSAGES", 500)
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
OLLAMA_MODEL = optional_env("OLLAMA_MODEL") or optional_env("LLM_MODEL") or "qwen2.5:14b-instruct-q8_0"
SEND_TELEGRAM = env_bool("SEND_TELEGRAM", True)
USE_MCP_ADAPTER = env_bool("USE_MCP_ADAPTER", True)
TELEGRAM_MCP_SRC = optional_env("TELEGRAM_MCP_SRC")
TELEGRAM_MCP_SITE_PACKAGES = optional_env("TELEGRAM_MCP_SITE_PACKAGES")


def get_analysis_window() -> tuple[str, str, str]:
    today = datetime.now(ZoneInfo(APP_TIMEZONE)).date()
    start_date = today - timedelta(days=DAYS_TO_ANALYZE)
    end_date = today

    return today.isoformat(), start_date.isoformat(), end_date.isoformat()


def format_date_range(start_date: str, end_date: str) -> str:
    if DAYS_TO_ANALYZE == 1:
        return start_date

    return f"{start_date} to {end_date}"


def parse_configured_sources(value: str) -> list[str] | None:
    sources = [source.strip() for source in value.split(",") if source.strip()]
    if not sources or sources == ["all"]:
        return None

    return sources


def parse_mcp_json(result: Any) -> dict[str, Any]:
    if isinstance(result, dict):
        return result

    if isinstance(result, list):
        for item in result:
            if not isinstance(item, dict) or item.get("type") != "text":
                continue

            text = item.get("text")
            if not isinstance(text, str):
                continue

            try:
                parsed = json.loads(text)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Could not parse MCP JSON: {text!r}") from exc

            if isinstance(parsed, dict):
                return parsed

    raise ValueError(f"Unexpected MCP result: {result!r}")


def extract_sources(list_sources_result: Any) -> list[str]:
    payload = parse_mcp_json(list_sources_result)
    raw_sources = payload.get("sources")
    if not isinstance(raw_sources, list):
        raise ValueError(f"list_sources response does not contain sources: {payload!r}")

    sources: list[str] = []
    for item in raw_sources:
        if not isinstance(item, dict):
            continue

        source = item.get("source")
        if isinstance(source, str) and source.strip():
            sources.append(source.strip())

    return sources


def messages_to_text(messages: list[dict[str, Any]]) -> str:
    rows: list[str] = []
    for index, message in enumerate(messages, start=1):
        timestamp = str(message.get("ts", ""))
        text = str(message.get("text", "")).strip()
        rows.append(f"{index}. [{timestamp}] {text}")

    return "\n\n".join(rows)


def build_digest_prompt(
    source: str,
    display_date: str,
    start_date: str,
    end_date: str,
    messages: list[dict[str, Any]],
) -> str:
    if not messages:
        return f"""
Напиши Telegram HTML digest українською.

Джерело: {source}
Дата для заголовка: {display_date}
Точний діапазон даних: {start_date} inclusive to {end_date} exclusive
Кількість повідомлень: 0

Формат відповіді:
<b>Digest: {source}</b>
<i>{display_date}</i>
Проаналізовано повідомлень: 0

За цю дату повідомлень не знайдено.
""".strip()

    return f"""
Ти аналізуєш Telegram-повідомлення і пишеш стислий digest українською для Telegram bot.

Правила:
- Використовуй тільки надані повідомлення.
- Не вигадуй повідомлення, авторів, рішень, дат або кількість.
- Не показуй час першого/останнього повідомлення або time span.
- Залишай source names, URLs, package names, class names і code terms без перекладу.
- Форматуй як Telegram HTML.
- Використовуй тільки HTML теги <b>, <i>, <code>.
- Не використовуй Markdown-таблиці.
- Тримай відповідь до 3500 символів.

Джерело: {source}
Дата для заголовка: {display_date}
Точний діапазон даних: {start_date} inclusive to {end_date} exclusive
Кількість повідомлень: {len(messages)}

Формат відповіді:
<b>Digest: {source}</b>
<i>{display_date}</i>
Проаналізовано повідомлень: {len(messages)}

<b>Головні теми</b>
1. <b>Коротка назва теми</b>
Короткий підсумок у 1-2 реченнях.
Ключові пункти:
- Основний аргумент або позиція.
- Ще один важливий пункт, якщо є.
Висновок: коротке рішення, консенсус або "Чіткого консенсусу немає".

<b>Короткі висновки</b>
- Найважливіший практичний висновок.

Повідомлення:
{messages_to_text(messages)}
""".strip()


def ask_ollama(prompt: str) -> str:
    payload = {
        "model": OLLAMA_MODEL,
        "stream": False,
        "messages": [
            {
                "role": "system",
                "content": "You produce concise Ukrainian Telegram HTML digests.",
            },
            {"role": "user", "content": prompt},
        ],
        "options": {
            "temperature": 0.2,
        },
    }
    data = json.dumps(payload).encode("utf-8")
    req = request.Request(
        f"{OLLAMA_BASE_URL.rstrip('/')}/api/chat",
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with request.urlopen(req, timeout=300) as response:
            result = json.loads(response.read().decode("utf-8"))
    except error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise ValueError(f"Ollama API error: {detail}") from exc
    except error.URLError as exc:
        raise ValueError(f"Could not connect to Ollama at {OLLAMA_BASE_URL}: {exc.reason}") from exc

    message = result.get("message")
    if not isinstance(message, dict) or not isinstance(message.get("content"), str):
        raise ValueError(f"Unexpected Ollama response: {result!r}")

    return message["content"].strip()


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
    configured_sources = parse_configured_sources(TELEGRAM_SOURCE)

    if USE_MCP_ADAPTER:
        sources, messages_by_source = await fetch_messages_with_mcp_adapter(
            configured_sources,
            start_date,
            end_date,
        )
    else:
        sources, messages_by_source = await fetch_messages_direct(
            configured_sources,
            start_date,
            end_date,
        )

    telegram = TelegramBotClient() if SEND_TELEGRAM else None

    for source in sources:
        messages = messages_by_source[source]
        print(f"Summarizing {source}: {len(messages)} messages")
        digest = ask_ollama(build_digest_prompt(source, display_date, start_date, end_date, messages))
        print(digest)
        if telegram:
            telegram.send_message(digest)


async def fetch_messages_with_mcp_adapter(
    configured_sources: list[str] | None,
    start_date: str,
    end_date: str,
) -> tuple[list[str], dict[str, list[dict[str, Any]]]]:
    from langchain_mcp_adapters.client import MultiServerMCPClient

    client = MultiServerMCPClient(
        {
            "telegram-mcp": MCPServerConfig.from_env().to_langchain_config()
        }
    )

    tools = await client.get_tools()
    tools_by_name = {tool.name: tool for tool in tools}
    list_sources_tool = tools_by_name.get("list_sources")
    read_messages_tool = tools_by_name.get("read_messages_by_date")
    if list_sources_tool is None or read_messages_tool is None:
        raise ValueError("MCP tools list_sources and read_messages_by_date are required")

    if configured_sources is None:
        sources = extract_sources(await list_sources_tool.ainvoke({}))
    else:
        sources = configured_sources

    if not sources:
        raise ValueError("No Telegram sources are available from MCP")

    messages_by_source: dict[str, list[dict[str, Any]]] = {}

    for source in sources:
        print(f"Fetching {source} for {format_date_range(start_date, end_date)}")
        result = await read_messages_tool.ainvoke(
            {
                "source": source,
                "start_date": start_date,
                "end_date": end_date,
                "max_messages": MAX_MESSAGES,
            }
        )
        payload = parse_mcp_json(result)
        messages = payload.get("messages")
        if not isinstance(messages, list):
            raise ValueError(f"read_messages_by_date response does not contain messages: {payload!r}")

        messages_by_source[source] = messages

    return sources, messages_by_source


async def fetch_messages_direct(
    configured_sources: list[str] | None,
    start_date: str,
    end_date: str,
) -> tuple[list[str], dict[str, list[dict[str, Any]]]]:
    if not TELEGRAM_MCP_SRC:
        raise ValueError("TELEGRAM_MCP_SRC is required when USE_MCP_ADAPTER=false")

    sys.path.insert(0, TELEGRAM_MCP_SRC)
    if TELEGRAM_MCP_SITE_PACKAGES:
        sys.path.insert(0, TELEGRAM_MCP_SITE_PACKAGES)

    from telegram_mcp.config import Config
    from telegram_mcp.reader import read_text_messages_by_date
    from telegram_mcp.telegram_client import build_client

    start = datetime.fromisoformat(start_date).date()
    end = datetime.fromisoformat(end_date).date()
    config = Config.from_env()
    sources = configured_sources or list(config.allowlist_sources)
    if not sources:
        raise ValueError("No Telegram sources are available from MCP config")

    missing = [source for source in sources if config.allowlist_sources and source not in config.allowlist_sources]
    if missing:
        raise ValueError(f"Sources are not allowlisted by MCP config: {', '.join(missing)}")

    messages_by_source: dict[str, list[dict[str, Any]]] = {}
    client = build_client(config)
    async with client:
        await client.start()
        for source in sources:
            print(f"Fetching {source} for {format_date_range(start_date, end_date)}")
            messages, truncated, next_offset_id = await read_text_messages_by_date(
                client,
                source,
                start,
                end,
                max_messages=MAX_MESSAGES,
            )
            if truncated:
                print(f"Warning: {source} result was truncated, next_offset_id={next_offset_id}")
            messages_by_source[source] = messages

    return sources, messages_by_source


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
