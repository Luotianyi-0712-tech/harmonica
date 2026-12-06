#!/usr/bin/env bash
# Environment probe + dependency setup for the deployed web app.
set -uo pipefail
cd "/home/luo/Desktop/新建文件夹" || { echo "CD_FAIL"; exit 1; }

echo "=== python ==="
python3 --version
echo "=== existing deps (system) ==="
python3 - <<'PY'
mods = ["fastapi", "uvicorn", "pydantic", "multipart"]
for m in mods:
    try:
        __import__(m)
        print(f"OK   {m}")
    except Exception as e:
        print(f"MISS {m}: {e}")
PY

echo "=== frontend dist ==="
ls -la frontend/dist 2>&1 | head

echo "=== port check ==="
for p in 8008 8009 8010 8011 8012; do
  if command -v ss >/dev/null 2>&1; then
    if ss -tln 2>/dev/null | grep -q ":$p "; then echo "$p BUSY"; else echo "$p FREE"; fi
  else
    if netstat -tln 2>/dev/null | grep -q ":$p "; then echo "$p BUSY"; else echo "$p FREE"; fi
  fi
done

echo "=== venv / pip ==="
python3 -m venv --help >/dev/null 2>&1 && echo "venv OK" || echo "venv MISS"
python3 -m pip --version 2>&1 | head -1
