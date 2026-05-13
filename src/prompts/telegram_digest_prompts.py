from __future__ import annotations

import json
from typing import Any


def build_chunk_summary_prompt(
    source: str,
    start_date: str,
    end_date: str,
    messages: list[dict[str, Any]],
) -> str:
    compact_messages = [_compact_message(message) for message in messages]
    message_ids = [message["id"] for message in compact_messages if message.get("id") is not None]
    start_message_id = message_ids[0] if message_ids else None
    end_message_id = message_ids[-1] if message_ids else None

    return f"""
You summarize one page of Telegram messages into structured JSON.

Rules:
- Use only the provided messages.
- Return valid JSON only. Do not wrap it in Markdown.
- The top-level JSON object must contain exactly these required keys: "chunk" and "topics".
- Do not rename "chunk" to "metadata", "summary", "result", or any other key.
- Preserve class names, package names, URLs, commands, config keys and errors exactly.
- Keep message IDs as evidence.
- Do not infer decisions without evidence.
- Mark uncertainty explicitly.
- Prefer fewer high-signal topics over many tiny fragments.
- Allowed topic status values: proposed, contested, accepted, rejected, resolved, unresolved, unclear, ongoing.

Source: {source}
Date range: {start_date} inclusive to {end_date} exclusive
Message count: {len(messages)}

Return this JSON shape:
{{
  "chunk": {{
    "source": "{source}",
    "start_message_id": {json.dumps(start_message_id, ensure_ascii=False)},
    "end_message_id": {json.dumps(end_message_id, ensure_ascii=False)},
    "message_count": {len(messages)}
  }},
  "topics": [
    {{
      "title": "Short factual topic title",
      "summary": "Short factual summary.",
      "positions": [
        {{
          "text": "Position or argument.",
          "evidence_message_ids": [1012]
        }}
      ],
      "decisions": [],
      "open_questions": [],
      "entities": ["Symfony"],
      "status": "unclear",
      "evidence_message_ids": [1012]
    }}
  ]
}}

Messages:
{json.dumps(compact_messages, ensure_ascii=False, indent=2)}
""".strip()


def build_chunk_summary_retry_prompt(
    source: str,
    start_date: str,
    end_date: str,
    messages: list[dict[str, Any]],
    invalid_payload: dict[str, Any],
    validation_error: str,
) -> str:
    compact_messages = [_compact_message(message) for message in messages]
    message_ids = [message["id"] for message in compact_messages if message.get("id") is not None]
    start_message_id = message_ids[0] if message_ids else None
    end_message_id = message_ids[-1] if message_ids else None

    return f"""
Your previous JSON response did not match the required schema.

Validation error:
{validation_error}

Previous invalid JSON:
{json.dumps(invalid_payload, ensure_ascii=False, indent=2)}

Fix the response by analyzing the messages again and returning the required schema.

Hard requirements:
- Return valid JSON only. Do not wrap it in Markdown.
- Top-level keys must be exactly "chunk" and "topics".
- Do not return "discussion_summary", "overall_summary", "summary", "result", or any wrapper object.
- Do not collapse multiple unrelated discussions into one general topic.
- Split the chunk into separate topics when the subject, problem, or decision differs.
- Use only provided messages.
- Keep message IDs as evidence.
- Allowed topic status values: proposed, contested, accepted, rejected, resolved, unresolved, unclear, ongoing.

Required JSON shape:
{{
  "chunk": {{
    "source": "{source}",
    "start_message_id": {json.dumps(start_message_id, ensure_ascii=False)},
    "end_message_id": {json.dumps(end_message_id, ensure_ascii=False)},
    "message_count": {len(messages)}
  }},
  "topics": [
    {{
      "title": "Short factual topic title",
      "summary": "Short factual summary.",
      "positions": [],
      "decisions": [],
      "open_questions": [],
      "entities": [],
      "status": "unclear",
      "evidence_message_ids": []
    }}
  ]
}}

Source: {source}
Date range: {start_date} inclusive to {end_date} exclusive
Message count: {len(messages)}

Messages:
{json.dumps(compact_messages, ensure_ascii=False, indent=2)}
""".strip()


def build_merge_prompt(current_state: dict[str, Any], chunk_summary: dict[str, Any]) -> str:
    return f"""
You merge one Telegram chunk summary into the current rolling topic map.

Rules:
- Return valid JSON only. Do not wrap it in Markdown.
- Merge topics by meaning, not title only.
- Keep separate topics separate if problem statements differ.
- Let later chunks update topic status when there is evidence.
- Preserve evidence_message_ids.
- Preserve unresolved questions.
- Do not invent messages, decisions, counts, or entities.
- Keep topic status within: proposed, contested, accepted, rejected, resolved, unresolved, unclear, ongoing.

Return the full updated topic map with this shape:
{{
  "source": "...",
  "date": "...",
  "processed_count": 0,
  "truncated": false,
  "topics": []
}}

Current topic map:
{json.dumps(current_state, ensure_ascii=False, indent=2)}

New chunk summary:
{json.dumps(chunk_summary, ensure_ascii=False, indent=2)}
""".strip()


def build_final_digest_prompt(source: str, display_date: str, state: dict[str, Any]) -> str:
    limited_note = ""
    if state.get("truncated") is True:
        limited_note = (
            "The run stopped at its configured page limit. Mention briefly in Ukrainian "
            "that analysis was limited by the configured page cap."
        )

    return f"""
Ти пишеш фінальний Telegram HTML digest українською з rolling topic map.

Правила:
- Використовуй тільки topic map нижче.
- Не вигадуй повідомлення, авторів, рішень, дат або кількість.
- Не показуй message IDs, якщо вони не потрібні для ясності.
- Не показуй внутрішні деталі pipeline.
- Залишай source names, URLs, package names, class names і code terms без перекладу.
- Форматуй як Telegram HTML.
- Використовуй тільки HTML теги <b>, <i>, <code>.
- Не використовуй Markdown.
- Тримай відповідь до 3500 символів, якщо можливо.
- {limited_note or "Не згадуй обмеження pipeline, якщо truncated=false."}

Формат відповіді:
<b>Digest: {source}</b>
<i>{display_date}</i>
Проаналізовано повідомлень: {int(state.get("processed_count", 0))}

<b>Головні теми</b>
1. <b>Short topic title</b>
Короткий підсумок у 1-2 реченнях.
Ключові пункти:
- Основний аргумент або позиція.
- Ще один важливий пункт.
Висновок: коротке рішення, консенсус або "Чіткого консенсусу немає".

<b>Короткі висновки</b>
- Назва теми: вирішено/не вирішено/триває, з головним консенсусом.

Якщо тем немає:
<b>Digest: {source}</b>
<i>{display_date}</i>
Проаналізовано повідомлень: {int(state.get("processed_count", 0))}

За цю дату повідомлень не знайдено.

Topic map:
{json.dumps(state, ensure_ascii=False, indent=2)}
""".strip()


def _compact_message(message: dict[str, Any]) -> dict[str, Any]:
    message_id = (
        message.get("id")
        or message.get("message_id")
        or message.get("offset_id")
        or message.get("telegram_message_id")
    )
    return {
        "id": message_id,
        "ts": message.get("ts") or message.get("date") or message.get("datetime"),
        "author": message.get("author") or message.get("sender") or message.get("from"),
        "text": message.get("text", ""),
    }
