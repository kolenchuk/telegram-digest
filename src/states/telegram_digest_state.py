from __future__ import annotations

from typing import Any, TypedDict

from src.clients import MessagePage
from src.schemas import TopicMap


class TelegramDigestState(TypedDict, total=False):
    source: str
    start_date: str
    end_date: str
    display_date: str
    page_size: int
    max_pages: int
    page_number: int
    resume_offset_id: int | None
    processed_count: int
    topic_map: TopicMap
    last_page: MessagePage
    last_chunk: dict[str, Any]
    digest: str
