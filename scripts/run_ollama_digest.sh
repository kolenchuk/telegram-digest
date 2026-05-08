#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

if [ -x .venv/bin/python ]; then
  exec .venv/bin/python client_olama.py
fi

exec python client_olama.py
