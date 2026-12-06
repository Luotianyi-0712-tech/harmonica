#!/usr/bin/env bash
# Full deployment: venv + deps + start uvicorn on the first free port (8008+).
set -uo pipefail
cd "/home/luo/Desktop/新建文件夹" || { echo "CD_FAIL"; exit 1; }

echo "=== [1/4] venv ==="
if [ ! -d .venv ]; then
  python3 -m venv .venv 2>&1 || { echo "VENV_FAIL"; exit 1; }
fi
VPY=".venv/bin/python"
VPIP=".venv/bin/pip"
# bootstrap pip inside the venv if ensurepip didn't provide it
if [ ! -x "$VPIP" ]; then
  echo "bootstrapping pip..."
  "$VPY" -m ensurepip --upgrade >/dev/null 2>&1
  if [ ! -x "$VPIP" ]; then
    curl -fsSL https://bootstrap.pypa.io/get-pip.py -o /tmp/get-pip.py 2>&1 || echo "GETPIP_DOWNLOAD_FAIL"
    "$VPY" /tmp/get-pip.py >/dev/null 2>&1
  fi
fi
"$VPY" -m pip --version 2>&1 | head -1

echo "=== [2/4] install deps ==="
"$VPY" -m pip install -q --upgrade pip >/dev/null 2>&1
"$VPY" -m pip install -q fastapi "uvicorn[standard]" python-multipart pydantic 2>&1 | tail -5
"$VPY" - <<'PY'
mods = ["fastapi", "uvicorn", "pydantic", "multipart"]
missing = []
for m in mods:
    try:
        __import__(m)
        print(f"OK   {m}")
    except Exception:
        missing.append(m); print(f"MISS {m}")
import sys
sys.exit(1 if missing else 0)
PY
[ $? -ne 0 ] && { echo "DEPS_FAIL"; exit 1; }

echo "=== [3/4] pick port + start ==="
PORT=""
for p in 8008 8009 8010 8011 8012 8013; do
  if ! (ss -tln 2>/dev/null | grep -q ":$p "); then PORT=$p; break; fi
done
[ -z "$PORT" ] && { echo "NO_FREE_PORT"; exit 1; }
echo "chosen port: $PORT"

# stop any previous instance we started
pkill -f "uvicorn backend.main:app" 2>/dev/null
sleep 1

mkdir -p logs
nohup "$VPY" -m uvicorn backend.main:app --host 0.0.0.0 --port "$PORT" \
  > logs/uvicorn.log 2>&1 &
echo $! > logs/uvicorn.pid
echo "started pid $(cat logs/uvicorn.pid)"

echo "=== [4/4] health check ==="
ok=0
for i in $(seq 1 20); do
  sleep 1
  if curl -fsS "http://127.0.0.1:$PORT/api/omr/engines" -o /tmp/health.json 2>/dev/null; then
    echo "HTTP OK on try $i"
    cat /tmp/health.json; echo
    ok=1; break
  fi
done
if [ "$ok" = "1" ]; then
  echo "DEPLOY_OK port=$PORT"
  echo "URL: http://100.86.115.47:$PORT"
else
  echo "HEALTH_FAIL — last log lines:"
  tail -20 logs/uvicorn.log
  exit 1
fi
