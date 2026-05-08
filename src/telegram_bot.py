from __future__ import annotations

import html
import json
import os
import re
from urllib import error, request

from dotenv import load_dotenv


TELEGRAM_MESSAGE_LIMIT = 4096
ALLOWED_HTML_TAGS = {"b", "i", "code"}
HTML_TAG_RE = re.compile(r"</?([a-zA-Z]+)>")


class TelegramBotClient:
    def __init__(self) -> None:
        load_dotenv()
        self.bot_token = os.getenv("TELEGRAM_BOT_TOKEN")
        self.chat_id = os.getenv("TELEGRAM_CHAT_ID")

        if not self.bot_token:
            raise ValueError("TELEGRAM_BOT_TOKEN is not set")
        if not self.chat_id:
            raise ValueError("TELEGRAM_CHAT_ID is not set")

    def send_message(self, text: str) -> None:
        safe_text = self._sanitize_telegram_html(text)
        for chunk in self._split_message(safe_text):
            self._send_chunk(chunk)

    def _send_chunk(self, text: str, parse_mode: str | None = "HTML") -> None:
        payload = {
            "chat_id": self.chat_id,
            "text": text,
            "disable_web_page_preview": True,
        }
        if parse_mode:
            payload["parse_mode"] = parse_mode

        data = json.dumps(payload).encode("utf-8")
        req = request.Request(
            f"https://api.telegram.org/bot{self.bot_token}/sendMessage",
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with request.urlopen(req, timeout=30) as response:
                if response.status >= 400:
                    raise ValueError(f"Telegram API returned HTTP {response.status}")
        except error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            if parse_mode and "can't parse entities" in detail.lower():
                self._send_chunk(self._to_plain_text(text), parse_mode=None)
                return
            raise ValueError(f"Telegram API error: {detail}") from exc
        except error.URLError as exc:
            raise ValueError(f"Could not connect to Telegram API: {exc.reason}") from exc

    def _split_message(self, text: str) -> list[str]:
        if not text:
            return ["No response was generated."]

        chunks: list[str] = []
        remaining = text

        while len(remaining) > TELEGRAM_MESSAGE_LIMIT:
            split_at = remaining.rfind("\n", 0, TELEGRAM_MESSAGE_LIMIT)
            if split_at <= 0:
                split_at = TELEGRAM_MESSAGE_LIMIT

            chunks.append(remaining[:split_at])
            remaining = remaining[split_at:].lstrip()

        chunks.append(remaining)
        return chunks

    def _sanitize_telegram_html(self, text: str) -> str:
        if not text:
            return ""

        result: list[str] = []
        position = 0

        for match in HTML_TAG_RE.finditer(text):
            result.append(html.escape(text[position:match.start()]))

            tag = match.group(1).lower()
            if tag in ALLOWED_HTML_TAGS:
                result.append(match.group(0).lower())
            else:
                result.append(html.escape(match.group(0)))

            position = match.end()

        result.append(html.escape(text[position:]))
        return "".join(result)

    def _to_plain_text(self, text: str) -> str:
        without_tags = HTML_TAG_RE.sub("", text)
        return html.unescape(without_tags)
