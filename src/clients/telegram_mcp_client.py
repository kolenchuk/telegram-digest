from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from langchain_mcp_adapters.client import MultiServerMCPClient

from src.config import MCPServerConfig


@dataclass(frozen=True)
class MessagePage:
    source: str
    messages: list[dict[str, Any]]
    truncated: bool
    next_offset_id: int | None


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


class TelegramMCPClient:
    def __init__(self, client: MultiServerMCPClient) -> None:
        self._client = client
        self._tools_by_name: dict[str, Any] | None = None

    @classmethod
    def from_env(cls) -> TelegramMCPClient:
        client = MultiServerMCPClient(
            {
                "telegram-mcp": MCPServerConfig.from_env().to_langchain_config()
            }
        )
        return cls(client)

    async def _tools(self) -> dict[str, Any]:
        if self._tools_by_name is None:
            tools = await self._client.get_tools()
            self._tools_by_name = {tool.name: tool for tool in tools}

            missing_tools = {"list_sources", "read_messages_by_date"} - set(self._tools_by_name)
            if missing_tools:
                missing = ", ".join(sorted(missing_tools))
                raise ValueError(f"MCP tools are not available: {missing}")

        return self._tools_by_name

    async def list_available_sources(self) -> list[str]:
        tools = await self._tools()
        return extract_sources(await tools["list_sources"].ainvoke({}))

    async def read_messages_page(
        self,
        source: str,
        start_date: str,
        end_date: str,
        max_messages: int,
        resume_offset_id: int | None = None,
    ) -> MessagePage:
        tools = await self._tools()
        arguments: dict[str, Any] = {
            "source": source,
            "start_date": start_date,
            "end_date": end_date,
            "max_messages": max_messages,
        }
        if resume_offset_id is not None:
            arguments["resume_offset_id"] = resume_offset_id

        payload = parse_mcp_json(await tools["read_messages_by_date"].ainvoke(arguments))
        messages = payload.get("messages")
        if not isinstance(messages, list):
            raise ValueError(f"read_messages_by_date response does not contain messages: {payload!r}")

        dict_messages: list[dict[str, Any]] = []
        for message in messages:
            if isinstance(message, dict):
                dict_messages.append(message)

        next_offset_id = payload.get("next_offset_id")
        if next_offset_id is not None and not isinstance(next_offset_id, int):
            raise ValueError(f"next_offset_id must be an integer or null: {payload!r}")

        return MessagePage(
            source=str(payload.get("source") or source),
            messages=dict_messages,
            truncated=bool(payload.get("truncated", False)),
            next_offset_id=next_offset_id,
        )
