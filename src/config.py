from __future__ import annotations

import os
import shlex
from dataclasses import dataclass

from dotenv import load_dotenv


TRUE_VALUES = {"1", "true", "yes", "on"}


def load_environment() -> None:
    load_dotenv()


def env_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default

    return value.strip().lower() in TRUE_VALUES


def env_int(name: str, default: int) -> int:
    value = os.getenv(name)
    if value is None or not value.strip():
        return default

    try:
        return int(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer") from exc


def optional_env(name: str) -> str | None:
    value = os.getenv(name)
    if value is None:
        return None

    value = value.strip()
    return value or None


@dataclass(frozen=True)
class MCPServerConfig:
    command: str
    args: list[str]
    pythonpath: str | None

    @classmethod
    def from_env(cls) -> MCPServerConfig:
        return cls(
            command=os.getenv("TELEGRAM_MCP_COMMAND", "python"),
            args=shlex.split(os.getenv("TELEGRAM_MCP_ARGS", "-m telegram_mcp.server --stdio")),
            pythonpath=optional_env("TELEGRAM_MCP_PYTHONPATH"),
        )

    def to_langchain_config(self) -> dict[str, object]:
        config: dict[str, object] = {
            "command": self.command,
            "args": self.args,
            "transport": "stdio",
        }
        if self.pythonpath:
            config["env"] = {"PYTHONPATH": self.pythonpath}

        return config
