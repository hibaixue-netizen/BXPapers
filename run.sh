#!/usr/bin/env bash
# Start the MVP server (offline engine by default).
#   ./run.sh                 -> http://127.0.0.1:8000
#   PORT=8001 ./run.sh
#   RGW_PROVIDER=ollama ./run.sh   (uses local Ollama if available, else offline)
set -euo pipefail
cd "$(dirname "$0")/backend"
exec uv run uvicorn app.main:app --host 127.0.0.1 --port "${PORT:-8000}"
