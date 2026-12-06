#!/usr/bin/env bash
# Install OMR engines (homr + oemer) into the project venv and verify imports.
set -uo pipefail
cd "/home/luo/Desktop/新建文件夹" || { echo "CD_FAIL"; exit 1; }
VPY=".venv/bin/python"

echo "=== install homr ==="
"$VPY" -m pip install -q homr 2>&1 | tail -6
echo "=== install oemer (TensorFlow, large) ==="
"$VPY" -m pip install -q oemer 2>&1 | tail -6

echo "=== verify imports ==="
"$VPY" - <<'PY'
for m in ("homr", "oemer"):
    try:
        __import__(m)
        print(f"OK   {m}")
    except Exception as e:
        print(f"MISS {m}: {e}")
PY

echo "=== engine status via API layer ==="
"$VPY" - <<'PY'
import sys
sys.path.insert(0, ".")
try:
    from engine.omr import engine_status
    for e in engine_status():
        print(e)
except Exception as ex:
    print("status err:", ex)
PY
