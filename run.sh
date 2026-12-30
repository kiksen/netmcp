#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"   # ins Projekt-Root wechseln

exec uv run --env-file .env fastmcp run src/netmcp/server.py:app \
  --transport http --host 127.0.0.1 --port 8005 \
  --reload --reload-dir src
