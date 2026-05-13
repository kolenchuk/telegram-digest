from __future__ import annotations

import unittest

from src.clients import extract_sources, parse_mcp_json


class MCPClientParsingTest(unittest.TestCase):
    def test_parse_mcp_json_accepts_text_content_payload(self) -> None:
        payload = parse_mcp_json([{"type": "text", "text": '{"messages": [], "truncated": false}'}])

        self.assertEqual({"messages": [], "truncated": False}, payload)

    def test_extract_sources_reads_source_names(self) -> None:
        sources = extract_sources(
            [
                {
                    "type": "text",
                    "text": '{"sources": [{"source": "symfony_php"}, {"source": "php_ua"}]}',
                }
            ]
        )

        self.assertEqual(["symfony_php", "php_ua"], sources)

    def test_parse_mcp_json_rejects_invalid_shape(self) -> None:
        with self.assertRaisesRegex(ValueError, "Unexpected MCP result"):
            parse_mcp_json(["not a content item"])


if __name__ == "__main__":
    unittest.main()
