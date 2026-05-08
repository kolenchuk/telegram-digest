from __future__ import annotations

from dataclasses import dataclass

from src.config import optional_env


SUPPORTED_PROVIDERS = {"openai", "groq", "google", "ollama"}


@dataclass(frozen=True)
class ModelConfig:
    provider: str
    model: str | None = None
    temperature: float = 0.2

    @classmethod
    def from_env(cls) -> ModelConfig:
        provider = (optional_env("LLM_PROVIDER") or "openai").lower()
        if provider == "olama":
            provider = "ollama"

        if provider not in SUPPORTED_PROVIDERS:
            supported = ", ".join(sorted(SUPPORTED_PROVIDERS))
            raise ValueError(f"Unsupported LLM_PROVIDER={provider!r}. Supported providers: {supported}")

        return cls(
            provider=provider,
            model=optional_env("LLM_MODEL") or optional_env(f"{provider.upper()}_MODEL"),
        )


def get_default_model(provider: str) -> str:
    defaults = {
        "openai": "gpt-4.1",
        "groq": "qwen/qwen3-32b",
        "google": "gemini-2.5-flash",
        "ollama": "qwen2.5:14b-instruct-q8_0",
    }
    return defaults[provider]


def require_env(name: str) -> None:
    if not optional_env(name):
        raise ValueError(f"{name} is required for the selected LLM provider")


def get_chat_model(config: ModelConfig | None = None):
    config = config or ModelConfig.from_env()
    model = config.model or get_default_model(config.provider)

    if config.provider == "openai":
        require_env("OPENAI_API_KEY")
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(model=model, temperature=config.temperature)

    if config.provider == "groq":
        require_env("GROQ_API_KEY")
        from langchain_groq import ChatGroq

        return ChatGroq(model=model, temperature=config.temperature)

    if config.provider == "google":
        require_env("GOOGLE_API_KEY")
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(model=model, temperature=config.temperature)

    if config.provider == "ollama":
        try:
            from langchain_ollama import ChatOllama
        except ImportError as exc:
            raise ValueError(
                "LLM_PROVIDER=ollama requires the langchain-ollama package. "
                "Install dependencies with `uv sync` or `pip install -r requirements.txt`."
            ) from exc

        return ChatOllama(
            model=model,
            base_url=optional_env("OLLAMA_BASE_URL") or "http://127.0.0.1:11434",
            temperature=config.temperature,
        )

    raise ValueError(f"Unsupported LLM_PROVIDER={config.provider!r}")
