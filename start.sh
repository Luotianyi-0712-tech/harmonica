#!/usr/bin/env bash
# 一键启动：前端没构建就先构建，然后用仓库自带的 venv（若有）跑 API。
# 只负责"构建 + 启动"；装依赖请先按 README 执行 pip install -r requirements.txt。
set -euo pipefail
cd "$(dirname "$0")"

if [ -x .venv/bin/python ]; then
  PY=.venv/bin/python
else
  PY="${PYTHON:-python3}"
fi
echo "python: $("$PY" -V 2>&1)"

if [ ! -d frontend/dist ]; then
  echo "[1/2] 构建前端…"
  npm --prefix frontend ci
  npm --prefix frontend run build
else
  echo "[1/2] 前端已构建，跳过（改了前端源码请重新 npm run build）"
fi

PORT="${PORT:-8000}"
echo "[2/2] 启动 API：http://0.0.0.0:${PORT}"
exec "$PY" -m uvicorn backend.main:app --host 0.0.0.0 --port "$PORT"
