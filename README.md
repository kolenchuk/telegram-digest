# Telegram Digest

Runs a LangChain agent with the Telegram MCP server from https://github.com/kolenchuk/telegram-mcp, prints a Ukrainian digest, and can send the same final message through a Telegram bot.

## Setup

Install dependencies:

```bash
uv sync
```

Or with pip:

```bash
pip install -r requirements.txt
```

Create a local `.env` from `.env.example`. Do not commit `.env`; it contains API keys and Telegram credentials.

```dotenv
OPENAI_API_KEY=
GROQ_API_KEY=
GOOGLE_API_KEY=
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=your_chat_id
LLM_PROVIDER=openai
LLM_MODEL=
APP_TIMEZONE=Europe/Kyiv
TELEGRAM_SOURCE=all
DAYS_TO_ANALYZE=1
MAX_MESSAGES=500
OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_MODEL=qwen2.5:14b-instruct-q8_0
SEND_TELEGRAM=true
TELEGRAM_MCP_COMMAND=python
TELEGRAM_MCP_ARGS="-m telegram_mcp.server --stdio"
TELEGRAM_MCP_PYTHONPATH=
```

`LLM_PROVIDER` supports `openai`, `groq`, and `google`. `openai` is the default. Set `LLM_MODEL` to override the hosted-provider model:

```dotenv
LLM_PROVIDER=groq
LLM_MODEL=qwen/qwen3-32b
```

If `LLM_MODEL` is empty, provider defaults are used:

| Provider | Default model |
| --- | --- |
| `openai` | `gpt-4.1` |
| `groq` | `qwen/qwen3-32b` |
| `google` | `gemini-2.5-flash` |

`TELEGRAM_MCP_COMMAND`, `TELEGRAM_MCP_ARGS`, and `TELEGRAM_MCP_PYTHONPATH` configure how the MCP server is launched. For a local editable MCP checkout, point them at that environment:

```dotenv
TELEGRAM_MCP_COMMAND=/path/to/telegram-mcp/.venv/bin/python
TELEGRAM_MCP_ARGS="-m telegram_mcp.server --stdio"
TELEGRAM_MCP_PYTHONPATH=/path/to/telegram-mcp/src
```

To get `TELEGRAM_CHAT_ID`, send any message to your bot, then open:

```text
https://api.telegram.org/bot<TELEGRAM_BOT_TOKEN>/getUpdates
```

Use the `message.chat.id` value from the response.

`TELEGRAM_SOURCE=all` analyzes every source returned by the MCP `list_sources` tool and sends one digest per source. To limit it, use a comma-separated list:

```dotenv
TELEGRAM_SOURCE=channel_name,another_channel
```

`DAYS_TO_ANALYZE=1` means yesterday: start date is today minus 1 day, and end date is today. The script passes this exact date range to the model so it does not guess the current date.

## Run

```bash
python main.py
```

The main agent uses `LLM_PROVIDER` and `LLM_MODEL`. Use `client_olama.py` for the separate Ollama variant.

## Ollama Local Digest

Use the separate local Ollama pipeline:

```bash
python client_olama.py
```

Select an Ollama model with `OLLAMA_MODEL`:

```bash
OLLAMA_MODEL=qwen2.5:3b python client_olama.py
```

Make sure Ollama is running in another terminal and the configured model is available:

```bash
ollama serve
```

Then, in a second terminal:

```bash
ollama pull qwen2.5:14b-instruct-q8_0
SEND_TELEGRAM=false python client_olama.py
```

The tested local model is `qwen2.5:14b-instruct-q8_0`. For faster but lower quality local runs, set `OLLAMA_MODEL=qwen2.5:3b`.

The Ollama variant calls MCP in application code, builds a prompt from fetched messages, and sends that prompt to Ollama. It does not expose MCP tools to the local model.

Hosted providers use MCP through agent tools. The model receives `list_sources` and `read_messages_by_date` as tools from `MultiServerMCPClient`.

## GitHub hygiene

The repository ignores local secrets, virtual environments, IDE files, Python caches, and runtime logs. Keep real values only in `.env`; publish only `.env.example`.

## Cron

Use the wrapper script so cron runs from the project directory:

```cron
0 9 * * * /path/to/telegram-digest/scripts/run_digest.sh >> /path/to/telegram-digest/digest.log 2>&1
```

This example sends the digest every day at 09:00 server time.

To run the local Ollama digest from cron:

```cron
0 9 * * * /path/to/telegram-digest/scripts/run_ollama_digest.sh >> /path/to/telegram-digest/digest.log 2>&1
```
