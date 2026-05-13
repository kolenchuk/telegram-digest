from __future__ import annotations

import os
from typing import Any

from langgraph.graph import END, START, StateGraph

from src.config import env_bool
from src.graphs.telegram_digest_config import (
    get_telegram_digest_max_pages,
    get_telegram_digest_page_size,
    parse_telegram_digest_sources,
)
from src.clients import TelegramMCPClient
from src.models.factory import ModelConfig, get_chat_model
from src.nodes import TelegramDigestNodes, route_after_fetch, route_after_merge
from src.states import TelegramDigestState
from src.telegram_bot import TelegramBotClient
from src.schemas import empty_topic_map


async def run_telegram_digest(
    model_config: ModelConfig,
    start_date: str,
    end_date: str,
    display_date: str,
) -> None:
    page_size = get_telegram_digest_page_size(model_config)
    max_pages = get_telegram_digest_max_pages(model_config)
    source_request = os.getenv("TELEGRAM_SOURCE", "all")
    send_telegram = env_bool("SEND_TELEGRAM", True)

    if page_size < 1:
        raise ValueError("DIGEST_PAGE_SIZE must be at least 1")
    if max_pages < 1:
        raise ValueError("DIGEST_MAX_PAGES must be at least 1")

    model = get_chat_model(model_config)
    json_model = model.bind(format="json") if model_config.provider == "ollama" else model
    mcp = TelegramMCPClient.from_env()
    sources = await resolve_sources(mcp, parse_telegram_digest_sources(source_request))
    telegram = TelegramBotClient() if send_telegram else None

    print(f"Using {model_config.provider} model: {model_config.model or 'default'}")
    print(f"LangGraph digest: page_size={page_size}, max_pages={max_pages}")
    print(f"Analyzing {', '.join(sources)} for {display_date}")

    for source in sources:
        digest = await run_telegram_digest_for_source(
            mcp=mcp,
            model=model,
            json_model=json_model,
            source=source,
            start_date=start_date,
            end_date=end_date,
            display_date=display_date,
            page_size=page_size,
            max_pages=max_pages,
        )
        print(digest)
        if telegram:
            telegram.send_message(digest)


async def resolve_sources(mcp: TelegramMCPClient, configured_sources: list[str] | None) -> list[str]:
    available_sources = await mcp.list_available_sources()
    if configured_sources is None:
        sources = available_sources
    else:
        available = set(available_sources)
        missing = [source for source in configured_sources if source not in available]
        if missing:
            raise ValueError(f"Requested Telegram sources are not available from MCP: {', '.join(missing)}")
        sources = configured_sources

    if not sources:
        raise ValueError("No Telegram sources are available from MCP")

    return sources


async def run_telegram_digest_for_source(
    *,
    mcp: TelegramMCPClient,
    model: Any,
    json_model: Any,
    source: str,
    start_date: str,
    end_date: str,
    display_date: str,
    page_size: int,
    max_pages: int,
) -> str:
    graph = build_telegram_digest_graph(mcp, model, json_model)
    result = await graph.ainvoke(
        {
            "source": source,
            "start_date": start_date,
            "end_date": end_date,
            "display_date": display_date,
            "page_size": page_size,
            "max_pages": max_pages,
            "page_number": 0,
            "resume_offset_id": None,
            "processed_count": 0,
            "topic_map": empty_topic_map(source, display_date),
        }
    )
    return str(result["digest"])


def build_telegram_digest_graph(mcp: TelegramMCPClient, model: Any, json_model: Any) -> Any:
    nodes = TelegramDigestNodes(mcp, model, json_model)

    graph = StateGraph(TelegramDigestState)
    graph.add_node("fetch_page", nodes.fetch_page)
    graph.add_node("summarize_page", nodes.summarize_page)
    graph.add_node("merge_page", nodes.merge_page)
    graph.add_node("set_next_page", nodes.set_next_page)
    graph.add_node("mark_truncated", nodes.mark_truncated)
    graph.add_node("render_digest", nodes.render_digest)

    graph.add_edge(START, "fetch_page")
    graph.add_conditional_edges(
        "fetch_page",
        route_after_fetch,
        {
            "summarize_page": "summarize_page",
            "render_digest": "render_digest",
        },
    )
    graph.add_edge("summarize_page", "merge_page")
    graph.add_conditional_edges(
        "merge_page",
        route_after_merge,
        {
            "set_next_page": "set_next_page",
            "mark_truncated": "mark_truncated",
            "render_digest": "render_digest",
        },
    )
    graph.add_edge("set_next_page", "fetch_page")
    graph.add_edge("mark_truncated", "render_digest")
    graph.add_edge("render_digest", END)

    return graph.compile()
