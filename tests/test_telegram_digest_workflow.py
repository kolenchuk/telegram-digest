from __future__ import annotations

import os
import unittest

from src.graphs.telegram_digest_config import (
    get_telegram_digest_max_pages,
    get_telegram_digest_page_size,
)
from src.services.telegram_digest_llm import (
    combine_chunk_summaries,
    normalize_chunk_summary_payload,
    render_empty_digest,
    split_messages,
)
from src.clients import MessagePage
from src.models.factory import ModelConfig
from src.nodes import route_after_fetch, route_after_merge


class TelegramDigestWorkflowTest(unittest.TestCase):
    def test_normalize_chunk_summary_adds_missing_chunk_metadata(self) -> None:
        payload = {
            "topics": [
                {
                    "title": "Topic",
                    "summary": "Summary",
                    "status": "unclear",
                }
            ]
        }
        messages = [
            {"id": 10, "text": "First"},
            {"id": 20, "text": "Second"},
        ]

        normalized = normalize_chunk_summary_payload(payload, "swarchua", messages)

        self.assertEqual("swarchua", normalized["chunk"]["source"])
        self.assertEqual(10, normalized["chunk"]["start_message_id"])
        self.assertEqual(20, normalized["chunk"]["end_message_id"])
        self.assertEqual(2, normalized["chunk"]["message_count"])
        self.assertEqual(payload["topics"], normalized["topics"])

    def test_normalize_chunk_summary_reads_nested_topics(self) -> None:
        payload = {
            "result": {
                "topics": [
                    {
                        "title": "Nested topic",
                        "summary": "Nested summary",
                        "status": "ongoing",
                    }
                ]
            }
        }

        normalized = normalize_chunk_summary_payload(payload, "swarchua", [{"id": 30}])

        self.assertEqual("Nested topic", normalized["topics"][0]["title"])
        self.assertEqual(30, normalized["chunk"]["start_message_id"])

    def test_normalize_chunk_summary_reads_topic_like_list_key(self) -> None:
        payload = {
            "main_topics": [
                {
                    "title": "Alternative key",
                    "summary": "Summary",
                    "status": "unclear",
                }
            ]
        }

        normalized = normalize_chunk_summary_payload(payload, "swarchua", [{"id": 40}])

        self.assertEqual("Alternative key", normalized["topics"][0]["title"])

    def test_render_empty_digest_is_deterministic(self) -> None:
        digest = render_empty_digest("symfony_php", "2026-05-11")

        self.assertEqual(
            "<b>Digest: symfony_php</b>\n"
            "<i>2026-05-11</i>\n"
            "Проаналізовано повідомлень: 0\n\n"
            "За цю дату повідомлень не знайдено.",
            digest,
        )

    def test_split_messages_keeps_both_halves_non_empty(self) -> None:
        left, right = split_messages([{"id": 1}, {"id": 2}, {"id": 3}])

        self.assertEqual([{"id": 1}], left)
        self.assertEqual([{"id": 2}, {"id": 3}], right)

    def test_combine_chunk_summaries_concatenates_topics(self) -> None:
        combined = combine_chunk_summaries(
            "swarchua",
            [{"id": 10}, {"id": 20}],
            [
                {"topics": [{"title": "A", "summary": "A", "status": "unclear"}]},
                {"topics": [{"title": "B", "summary": "B", "status": "ongoing"}]},
            ],
        )

        self.assertEqual(10, combined["chunk"]["start_message_id"])
        self.assertEqual(20, combined["chunk"]["end_message_id"])
        self.assertEqual(["A", "B"], [topic["title"] for topic in combined["topics"]])

    def test_ollama_digest_limits_use_ollama_overrides(self) -> None:
        self.addCleanup(os.environ.pop, "OLLAMA_DIGEST_PAGE_SIZE", None)
        self.addCleanup(os.environ.pop, "OLLAMA_DIGEST_MAX_PAGES", None)
        os.environ["OLLAMA_DIGEST_PAGE_SIZE"] = "20"
        os.environ["OLLAMA_DIGEST_MAX_PAGES"] = "10"

        config = ModelConfig(provider="ollama")

        self.assertEqual(20, get_telegram_digest_page_size(config))
        self.assertEqual(10, get_telegram_digest_max_pages(config))

    def test_groq_digest_limits_use_groq_overrides(self) -> None:
        self.addCleanup(os.environ.pop, "GROQ_DIGEST_PAGE_SIZE", None)
        self.addCleanup(os.environ.pop, "GROQ_DIGEST_MAX_PAGES", None)
        os.environ["GROQ_DIGEST_PAGE_SIZE"] = "30"
        os.environ["GROQ_DIGEST_MAX_PAGES"] = "30"

        config = ModelConfig(provider="groq")

        self.assertEqual(30, get_telegram_digest_page_size(config))
        self.assertEqual(30, get_telegram_digest_max_pages(config))

    def test_groq_digest_limits_use_smaller_defaults(self) -> None:
        self.addCleanup(os.environ.pop, "DIGEST_PAGE_SIZE", None)
        self.addCleanup(os.environ.pop, "DIGEST_MAX_PAGES", None)
        self.addCleanup(os.environ.pop, "GROQ_DIGEST_PAGE_SIZE", None)
        self.addCleanup(os.environ.pop, "GROQ_DIGEST_MAX_PAGES", None)
        os.environ.pop("DIGEST_PAGE_SIZE", None)
        os.environ.pop("DIGEST_MAX_PAGES", None)
        os.environ.pop("GROQ_DIGEST_PAGE_SIZE", None)
        os.environ.pop("GROQ_DIGEST_MAX_PAGES", None)

        config = ModelConfig(provider="groq")

        self.assertEqual(30, get_telegram_digest_page_size(config))
        self.assertEqual(30, get_telegram_digest_max_pages(config))

    def test_hosted_digest_limits_use_global_defaults(self) -> None:
        self.addCleanup(os.environ.pop, "DIGEST_PAGE_SIZE", None)
        self.addCleanup(os.environ.pop, "DIGEST_MAX_PAGES", None)
        os.environ.pop("DIGEST_PAGE_SIZE", None)
        os.environ.pop("DIGEST_MAX_PAGES", None)

        config = ModelConfig(provider="openai")

        self.assertEqual(100, get_telegram_digest_page_size(config))
        self.assertEqual(20, get_telegram_digest_max_pages(config))

    def test_graph_routes_empty_page_to_render(self) -> None:
        state = {
            "last_page": MessagePage(
                source="swarchua",
                messages=[],
                truncated=False,
                next_offset_id=None,
            )
        }

        self.assertEqual("render_digest", route_after_fetch(state))

    def test_graph_routes_truncated_page_to_next_page(self) -> None:
        state = {
            "last_page": MessagePage(
                source="swarchua",
                messages=[{"id": 1}],
                truncated=True,
                next_offset_id=100,
            ),
            "page_number": 1,
            "max_pages": 2,
        }

        self.assertEqual("set_next_page", route_after_merge(state))

    def test_graph_routes_max_page_truncation_to_marker(self) -> None:
        state = {
            "last_page": MessagePage(
                source="swarchua",
                messages=[{"id": 1}],
                truncated=True,
                next_offset_id=100,
            ),
            "page_number": 2,
            "max_pages": 2,
        }

        self.assertEqual("mark_truncated", route_after_merge(state))


if __name__ == "__main__":
    unittest.main()
