from __future__ import annotations

import json
from typing import Any

from src.schemas.topic import ChunkSummary, TopicMap


ALLOWED_STATUSES = {
    "proposed",
    "contested",
    "accepted",
    "rejected",
    "resolved",
    "unresolved",
    "unclear",
    "ongoing",
}


def require_json_object(text: str) -> dict[str, Any]:
    value = text.strip()
    decoder = json.JSONDecoder()
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError as exc:
        parsed = _extract_json_object(value, decoder)
        if parsed is None:
            raise ValueError(f"LLM returned invalid JSON: {exc.msg} at line {exc.lineno}, column {exc.colno}") from exc

    if not isinstance(parsed, dict):
        raise ValueError("LLM JSON response must be an object")

    return parsed


def _extract_json_object(value: str, decoder: json.JSONDecoder) -> dict[str, Any] | None:
    if value.startswith("```"):
        parsed = _extract_json_object_from_markdown_fence(value, decoder)
        if parsed is not None:
            return parsed

    think_end = value.rfind("</think>")
    if think_end != -1:
        parsed = _extract_json_object_from_offset(value, decoder, think_end + len("</think>"))
        if parsed is not None:
            return parsed

    return _extract_json_object_from_offset(value, decoder, 0)


def _extract_json_object_from_markdown_fence(value: str, decoder: json.JSONDecoder) -> dict[str, Any] | None:
    lines = value.splitlines()
    if not lines or not lines[0].startswith("```"):
        return None

    closing_index = None
    for index, line in enumerate(lines[1:], start=1):
        if line.strip() == "```":
            closing_index = index
            break

    if closing_index is None:
        return None

    fenced_content = "\n".join(lines[1:closing_index]).strip()
    try:
        parsed = json.loads(fenced_content)
    except json.JSONDecodeError:
        return _extract_json_object_from_offset(fenced_content, decoder, 0)

    if isinstance(parsed, dict):
        return parsed

    return None


def _extract_json_object_from_offset(
    value: str,
    decoder: json.JSONDecoder,
    start: int,
) -> dict[str, Any] | None:
    for index, character in enumerate(value):
        if index < start:
            continue
        if character != "{":
            continue

        try:
            parsed, _ = decoder.raw_decode(value[index:])
        except json.JSONDecodeError:
            continue

        if isinstance(parsed, dict):
            return parsed

    return None


def empty_topic_map(source: str, display_date: str) -> TopicMap:
    return {
        "source": source,
        "date": display_date,
        "processed_count": 0,
        "truncated": False,
        "topics": [],
    }


def validate_chunk_summary(payload: dict[str, Any]) -> ChunkSummary:
    chunk = payload.get("chunk")
    topics = payload.get("topics")
    if not isinstance(chunk, dict):
        raise ValueError("Chunk summary is missing required object key: chunk")
    if not isinstance(topics, list):
        raise ValueError("Chunk summary is missing required list key: topics")

    for topic in topics:
        _validate_topic(topic, "chunk summary")

    return {"chunk": chunk, "topics": topics}


def validate_topic_map(payload: dict[str, Any]) -> TopicMap:
    for key in ("source", "date", "processed_count", "truncated", "topics"):
        if key not in payload:
            raise ValueError(f"Topic map is missing required key: {key}")

    if not isinstance(payload["source"], str):
        raise ValueError("Topic map key source must be a string")
    if not isinstance(payload["date"], str):
        raise ValueError("Topic map key date must be a string")
    if not isinstance(payload["processed_count"], int):
        raise ValueError("Topic map key processed_count must be an integer")
    if not isinstance(payload["truncated"], bool):
        raise ValueError("Topic map key truncated must be a boolean")
    if not isinstance(payload["topics"], list):
        raise ValueError("Topic map key topics must be a list")

    for topic in payload["topics"]:
        _validate_topic(topic, "topic map")

    return {
        "source": payload["source"],
        "date": payload["date"],
        "processed_count": payload["processed_count"],
        "truncated": payload["truncated"],
        "topics": payload["topics"],
    }


def _validate_topic(topic: Any, context: str) -> None:
    if not isinstance(topic, dict):
        raise ValueError(f"Every topic in {context} must be an object")

    for key in ("title", "summary", "status"):
        if key not in topic:
            raise ValueError(f"Topic in {context} is missing required key: {key}")
        if not isinstance(topic[key], str):
            raise ValueError(f"Topic key {key} in {context} must be a string")

    if topic["status"] not in ALLOWED_STATUSES:
        allowed = ", ".join(sorted(ALLOWED_STATUSES))
        raise ValueError(f"Topic status {topic['status']!r} is invalid. Allowed values: {allowed}")

    for key in ("positions", "decisions", "open_questions"):
        if key in topic and not isinstance(topic[key], list):
            raise ValueError(f"Topic key {key} in {context} must be a list")

    if "entities" in topic and not isinstance(topic["entities"], list):
        raise ValueError(f"Topic key entities in {context} must be a list")

    if "evidence_message_ids" in topic and not isinstance(topic["evidence_message_ids"], list):
        raise ValueError(f"Topic key evidence_message_ids in {context} must be a list")
