from langchain_core.messages import SystemMessage, HumanMessage
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain.agents import create_agent
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from typing import Any
import asyncio
import os

from src.config import MCPServerConfig, env_bool, env_int, load_environment
from src.models.factory import ModelConfig, get_chat_model
from src.telegram_bot import TelegramBotClient


load_environment()

APP_TIMEZONE = os.getenv("APP_TIMEZONE", "Europe/Kyiv")
TELEGRAM_SOURCE = os.getenv("TELEGRAM_SOURCE", "all")
DAYS_TO_ANALYZE = env_int("DAYS_TO_ANALYZE", 1)
MAX_MESSAGES = env_int("MAX_MESSAGES", 500)
SEND_TELEGRAM = env_bool("SEND_TELEGRAM", True)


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


def message_content_to_text(content: Any) -> str:
    if isinstance(content, str):
        return content

    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and isinstance(item.get("text"), str):
                parts.append(item["text"])

        if parts:
            return "\n".join(parts)

    return str(content)


def build_system_prompt(today: str) -> str:
    return f"""
You analyze Telegram channel discussions through MCP tools and produce a concise Telegram bot digest.

Runtime context:
- Current date: {today}
- Timezone: {APP_TIMEZONE}
- Never infer today's date from model knowledge.
- Use only the concrete channel, start_date, and end_date from the user message.

Tool workflow:
1. Call list_sources before reading messages.
2. If the user requested source=all, analyze every source returned by list_sources.
3. If the user requested one or more concrete sources, verify each requested source exists in list_sources.
4. For each source you analyze, call read_messages_by_date with exactly:
   - source set to the concrete source currently being analyzed
   - start_date from the user message, inclusive
   - end_date from the user message, exclusive
   - max_messages={MAX_MESSAGES}
5. If the result is truncated, continue with resume_offset_id until the requested period is covered or there are no more messages.
6. Analyze only fetched messages from the requested period.

Analysis rules:
- Group replies and follow-ups into the same topic.
- Separate unrelated discussions even if they are interleaved.
- Prefer fewer high-signal topics over many tiny fragments.
- State uncertainty when a conclusion is unclear.
- Do not invent messages, authors, decisions, dates, or counts.

Telegram output rules:
- Write the final digest in Ukrainian.
- Keep source names, dates, URLs, package names, class names, and code terms unchanged.
- Output valid Telegram HTML, not Markdown.
- Use only these tags: <b>, <i>, <code>.
- Escape literal <, >, and & in copied message text.
- Keep the digest under 3500 characters when possible.
- Do not use tables.
- Do not include tool names, internal reasoning, or implementation details.
- Do not show first message time, last message time, or time span.
- Preserve the meaning of the SKILL.md output fields, adapted for Telegram.

Required format:
<b>Digest: SOURCE</b>
<i>DATE</i>
Проаналізовано повідомлень: COUNT

<b>Головні теми</b>
1. <b>Short topic title</b>
Короткий підсумок у 1-2 реченнях.
Ключові пункти:
- Основний аргумент або позиція.
- Ще один важливий пункт.
Висновок: коротке рішення, консенсус або "Чіткого консенсусу немає".

2. <b>Short topic title</b>
Короткий підсумок у 1-2 реченнях.
Ключові пункти:
- Основний аргумент або позиція.
- Ще один важливий пункт.
Висновок: коротке рішення, консенсус або "Чіткого консенсусу немає".

<b>Короткі висновки</b>
- Назва теми: вирішено/не вирішено/триває, з головним консенсусом.
- Назва теми: вирішено/не вирішено/триває, з головним консенсусом.

If there are no messages:
<b>Digest: SOURCE</b>
<i>DATE</i>
Проаналізовано повідомлень: 0

За цю дату повідомлень не знайдено.
""".strip()


async def main():
    model_config = ModelConfig.from_env()
    if model_config.provider == "ollama":
        raise ValueError("Use client_olama.py for the Ollama variant.")

    await run_digest_agent(model_config)


async def run_digest_agent(model_config: ModelConfig):
    today, start_date, end_date = get_analysis_window()
    display_date = format_date_range(start_date, end_date)
    client = MultiServerMCPClient(
        {
            "telegram-mcp": MCPServerConfig.from_env().to_langchain_config()
        }
    )

    system_prompt = build_system_prompt(today)
    tools = await client.get_tools()
    tool_names = {tool.name for tool in tools}
    missing_tools = {"list_sources", "read_messages_by_date"} - tool_names
    if missing_tools:
        missing = ", ".join(sorted(missing_tools))
        raise ValueError(f"MCP tools are not available: {missing}")

    model = get_chat_model(model_config)
    print(f"Using {model_config.provider} model: {model_config.model or 'default'}")
    agent = create_agent(model, tools, system_prompt=SystemMessage(
        content=[
            {
                "type": "text",
                "text": system_prompt,
            }])
                         )
    telegram = TelegramBotClient() if SEND_TELEGRAM else None

    configured_sources = parse_configured_sources(TELEGRAM_SOURCE)
    source_request = "all" if configured_sources is None else ", ".join(configured_sources)
    print(f"Analyzing {source_request} for {display_date}")
    user_prompt = (
        f"Analyze Telegram source_request={source_request} for the exact date range "
        f"{start_date} inclusive to {end_date} exclusive. "
        "Use your MCP tools to list available sources and read messages. "
        "Do not rely on application-provided message content; fetch the messages yourself with tools. "
        f"In each digest header, display only this date: {display_date}. "
        "Write the final digest in Ukrainian. "
        "Include the message count as 'Проаналізовано повідомлень: COUNT'. "
        "Do not include first message time, last message time, or time span. "
        f"Use start_date={start_date}, end_date={end_date}, and max_messages={MAX_MESSAGES}. "
        "Do not substitute any other date."
    )
    response = await agent.ainvoke({"messages": [HumanMessage(user_prompt)]})
    final_message = message_content_to_text(response["messages"][-1].content)
    print(final_message)
    if telegram:
        telegram.send_message(final_message)

if __name__ == "__main__":
    asyncio.run(main())
