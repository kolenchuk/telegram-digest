from __future__ import annotations

from typing import Any, TypedDict


class Topic(TypedDict, total=False):
    title: str
    summary: str
    positions: list[dict[str, Any]]
    decisions: list[dict[str, Any]]
    open_questions: list[dict[str, Any]]
    entities: list[str]
    status: str
    evidence_message_ids: list[int]


class ChunkSummary(TypedDict):
    chunk: dict[str, Any]
    topics: list[Topic]


class TopicMap(TypedDict):
    source: str
    date: str
    processed_count: int
    truncated: bool
    topics: list[Topic]
