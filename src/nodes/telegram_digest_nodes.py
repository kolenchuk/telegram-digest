from __future__ import annotations

from typing import Any, Literal

from src.services.telegram_digest_llm import (
    merge_topic_state,
    render_empty_digest,
    render_final_digest,
    summarize_chunk,
)
from src.clients import TelegramMCPClient
from src.states import TelegramDigestState


TelegramDigestRoute = Literal["summarize_page", "render_digest", "set_next_page", "mark_truncated"]


class TelegramDigestNodes:
    def __init__(self, mcp: TelegramMCPClient, model: Any, json_model: Any) -> None:
        self._mcp = mcp
        self._model = model
        self._json_model = json_model

    async def fetch_page(self, state: TelegramDigestState) -> dict[str, Any]:
        page_number = int(state.get("page_number", 0)) + 1
        source = state["source"]
        print(f"Fetching {source} page {page_number} ...")
        page = await self._mcp.read_messages_page(
            source=source,
            start_date=state["start_date"],
            end_date=state["end_date"],
            max_messages=state["page_size"],
            resume_offset_id=state.get("resume_offset_id"),
        )
        return {
            "page_number": page_number,
            "last_page": page,
        }

    async def summarize_page(self, state: TelegramDigestState) -> dict[str, Any]:
        page = state["last_page"]
        print(f"Summarizing {state['source']} page {state['page_number']}: {len(page.messages)} messages")
        chunk = await summarize_chunk(
            self._json_model,
            state["source"],
            state["start_date"],
            state["end_date"],
            page.messages,
        )
        return {"last_chunk": chunk}

    async def merge_page(self, state: TelegramDigestState) -> dict[str, Any]:
        page = state["last_page"]
        processed_count = int(state.get("processed_count", 0)) + len(page.messages)
        topic_map = dict(state["topic_map"])
        topic_map["processed_count"] = processed_count

        print(f"Merging {state['source']} page {state['page_number']}")
        merged = await merge_topic_state(self._json_model, topic_map, state["last_chunk"])
        merged["source"] = state["source"]
        merged["date"] = state["display_date"]
        merged["processed_count"] = processed_count
        merged["truncated"] = False
        return {
            "processed_count": processed_count,
            "topic_map": merged,
        }

    async def set_next_page(self, state: TelegramDigestState) -> dict[str, Any]:
        return {"resume_offset_id": state["last_page"].next_offset_id}

    async def mark_truncated(self, state: TelegramDigestState) -> dict[str, Any]:
        topic_map = dict(state["topic_map"])
        topic_map["truncated"] = True
        return {"topic_map": topic_map}

    async def render_digest(self, state: TelegramDigestState) -> dict[str, Any]:
        source = state["source"]
        processed_count = int(state.get("processed_count", 0))
        print(f"Rendering final digest for {source}: {processed_count} messages processed")
        if processed_count == 0:
            digest = render_empty_digest(source, state["display_date"])
        else:
            digest = await render_final_digest(self._model, source, state["display_date"], state["topic_map"])

        return {"digest": digest}


def route_after_fetch(state: TelegramDigestState) -> TelegramDigestRoute:
    if not state["last_page"].messages:
        return "render_digest"

    return "summarize_page"


def route_after_merge(state: TelegramDigestState) -> TelegramDigestRoute:
    page = state["last_page"]
    if not page.truncated or page.next_offset_id is None:
        return "render_digest"

    if int(state["page_number"]) >= int(state["max_pages"]):
        return "mark_truncated"

    return "set_next_page"
