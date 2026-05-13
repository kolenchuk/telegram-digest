from __future__ import annotations

import json
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from src.prompts.telegram_digest_prompts import (
    build_chunk_summary_prompt,
    build_chunk_summary_retry_prompt,
    build_final_digest_prompt,
    build_merge_prompt,
)
from src.schemas import TopicMap, require_json_object, validate_chunk_summary, validate_topic_map


CHUNK_SUMMARY_SYSTEM = (
    "You convert Telegram message pages into compact, factual JSON summaries. "
    "Return raw JSON only."
)
MERGE_SYSTEM = (
    "You maintain a rolling topic map from Telegram chunk summaries. "
    "Return raw JSON only."
)
FINAL_DIGEST_SYSTEM = "You produce concise Ukrainian Telegram HTML digests."


async def summarize_chunk(
    model: Any,
    source: str,
    start_date: str,
    end_date: str,
    messages: list[dict[str, Any]],
) -> dict[str, Any]:
    try:
        return await summarize_chunk_once(model, source, start_date, end_date, messages)
    except ValueError as exc:
        if len(messages) <= 1:
            raise

        left_messages, right_messages = split_messages(messages)
        print(
            f"Chunk summary failed for {len(messages)} messages: {exc}. "
            f"Splitting into {len(left_messages)} and {len(right_messages)} messages."
        )
        left = await summarize_chunk(model, source, start_date, end_date, left_messages)
        right = await summarize_chunk(model, source, start_date, end_date, right_messages)
        return combine_chunk_summaries(source, messages, [left, right])


async def summarize_chunk_once(
    model: Any,
    source: str,
    start_date: str,
    end_date: str,
    messages: list[dict[str, Any]],
) -> dict[str, Any]:
    prompt = build_chunk_summary_prompt(source, start_date, end_date, messages)
    payload = await ainvoke_json(model, prompt, CHUNK_SUMMARY_SYSTEM)
    payload = normalize_chunk_summary_payload(payload, source, messages)
    try:
        chunk = validate_chunk_summary(payload)
    except ValueError as exc:
        print("Invalid chunk summary payload:")
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        retry_prompt = build_chunk_summary_retry_prompt(
            source,
            start_date,
            end_date,
            messages,
            payload,
            str(exc),
        )
        print("Retrying chunk summary with stricter schema prompt")
        retry_payload = await ainvoke_json(model, retry_prompt, CHUNK_SUMMARY_SYSTEM)
        retry_payload = normalize_chunk_summary_payload(retry_payload, source, messages)
        chunk = validate_chunk_summary(retry_payload)
    chunk["chunk"]["source"] = source
    chunk["chunk"]["message_count"] = len(messages)
    return chunk


def split_messages(messages: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    midpoint = max(1, len(messages) // 2)
    return messages[:midpoint], messages[midpoint:]


def combine_chunk_summaries(
    source: str,
    messages: list[dict[str, Any]],
    summaries: list[dict[str, Any]],
) -> dict[str, Any]:
    topics: list[Any] = []
    for summary in summaries:
        summary_topics = summary.get("topics", [])
        if isinstance(summary_topics, list):
            topics.extend(summary_topics)

    message_ids = [extract_message_id(message) for message in messages]
    message_ids = [message_id for message_id in message_ids if message_id is not None]
    return {
        "chunk": {
            "source": source,
            "start_message_id": message_ids[0] if message_ids else None,
            "end_message_id": message_ids[-1] if message_ids else None,
            "message_count": len(messages),
        },
        "topics": topics,
    }


def normalize_chunk_summary_payload(
    payload: dict[str, Any],
    source: str,
    messages: list[dict[str, Any]],
) -> dict[str, Any]:
    if isinstance(payload.get("chunk"), dict) and isinstance(payload.get("topics"), list):
        return payload

    topics = extract_topics_payload(payload)
    if topics is None:
        return payload

    message_ids = [extract_message_id(message) for message in messages]
    message_ids = [message_id for message_id in message_ids if message_id is not None]
    return {
        "chunk": {
            "source": source,
            "start_message_id": message_ids[0] if message_ids else None,
            "end_message_id": message_ids[-1] if message_ids else None,
            "message_count": len(messages),
        },
        "topics": topics,
    }


def extract_topics_payload(payload: dict[str, Any]) -> list[Any] | None:
    topics = payload.get("topics")
    if isinstance(topics, list):
        return topics

    for key in ("summary", "result", "response", "data", "analysis", "chunk_summary"):
        nested = payload.get(key)
        if isinstance(nested, dict):
            nested_topics = extract_topics_payload(nested)
            if nested_topics is not None:
                return nested_topics

    for value in payload.values():
        if _looks_like_topic_list(value):
            return value

    return None


def _looks_like_topic_list(value: Any) -> bool:
    if not isinstance(value, list):
        return False
    if not value:
        return True

    return all(
        isinstance(item, dict)
        and (
            "title" in item
            or "summary" in item
            or "positions" in item
            or "decisions" in item
            or "open_questions" in item
        )
        for item in value
    )


def extract_message_id(message: dict[str, Any]) -> Any:
    return (
        message.get("id")
        or message.get("message_id")
        or message.get("offset_id")
        or message.get("telegram_message_id")
    )


async def merge_topic_state(model: Any, current_state: TopicMap, chunk_summary: dict[str, Any]) -> TopicMap:
    prompt = build_merge_prompt(current_state, chunk_summary)
    payload = await ainvoke_json(model, prompt, MERGE_SYSTEM)
    return validate_topic_map(payload)


async def render_final_digest(model: Any, source: str, display_date: str, state: TopicMap) -> str:
    prompt = build_final_digest_prompt(source, display_date, state)
    return await ainvoke_text(model, prompt, FINAL_DIGEST_SYSTEM)


def render_empty_digest(source: str, display_date: str) -> str:
    return f"""
<b>Digest: {source}</b>
<i>{display_date}</i>
Проаналізовано повідомлень: 0

За цю дату повідомлень не знайдено.
""".strip()


async def ainvoke_json(model: Any, prompt: str, system: str) -> dict[str, Any]:
    text = await ainvoke_text(model, prompt, system)
    try:
        return require_json_object(text)
    except ValueError as exc:
        print(f"JSON parse error: {exc}")
        print(f"Raw LLM response:\n{text}")
        raise


async def ainvoke_text(model: Any, prompt: str, system: str) -> str:
    response = await model.ainvoke(
        [
            SystemMessage(content=system),
            HumanMessage(content=prompt),
        ]
    )
    return message_content_to_text(response.content).strip()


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
