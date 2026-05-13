from __future__ import annotations

import unittest

from src.schemas import require_json_object, validate_chunk_summary, validate_topic_map


class TopicMapTest(unittest.TestCase):
    def test_require_json_object_rejects_markdown_fence(self) -> None:
        with self.assertRaisesRegex(ValueError, "Markdown fenced block"):
            require_json_object('```json\n{"topics": []}\n```')

    def test_validate_chunk_summary_allows_empty_topics(self) -> None:
        summary = validate_chunk_summary({"chunk": {"message_count": 0}, "topics": []})

        self.assertEqual([], summary["topics"])

    def test_validate_chunk_summary_rejects_invalid_status(self) -> None:
        with self.assertRaisesRegex(ValueError, "invalid"):
            validate_chunk_summary(
                {
                    "chunk": {},
                    "topics": [
                        {
                            "title": "Topic",
                            "summary": "Summary",
                            "status": "done",
                        }
                    ],
                }
            )

    def test_validate_topic_map_requires_processed_count(self) -> None:
        with self.assertRaisesRegex(ValueError, "processed_count"):
            validate_topic_map(
                {
                    "source": "symfony_php",
                    "date": "2026-05-11",
                    "truncated": False,
                    "topics": [],
                }
            )


if __name__ == "__main__":
    unittest.main()
