#!/usr/bin/env bash
# Restart the web app fully detached (survives SSH session close).
cd "/home/luo/Desktop/新建文件夹" || exit 1
VPY=".venv/bin/python"

pkill -f "uvicorn backend.main:app" 2>/dev/null
sleep 1
mkdir -p logs
setsid nohup "$VPY" -m uvicorn backend.main:app --host 0.0.0.0 --port 8008 \
  > logs/uvicorn.log 2>&1 < /dev/null &
disown
echo "started pid $!"
sleep 5
echo "=== engines ==="
curl -fsS http://127.0.0.1:8008/api/omr/engines 2>&1
echo
echo "=== log tail ==="
tail -5 logs/uvicorn.log
