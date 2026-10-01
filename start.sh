#!/usr/bin/env bash
# Linux one-shot launcher: build frontend (if needed) + start the API.
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -d frontend/dist ]; then
  echo "[1/2] building frontend…"
  npm --prefix frontend ci
  npm --prefix frontend run build
else
  echo "[1/2] frontend already built, skipping"
fi

echo "[2/2] starting API on http://0.0.0.0:8000 …"
exec python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
