#!/usr/bin/env bash
cd "/home/luo/Desktop/新建文件夹" || exit 1
VPY=".venv/bin/python"

echo "=== install CPU onnxruntime ==="
"$VPY" -m pip install -q "onnxruntime==1.30.0" 2>&1 | tail -4

echo "=== verify ==="
"$VPY" - <<'PY'
import onnxruntime as ort
print("onnxruntime", ort.__version__)
print("providers:", ort.get_available_providers())
from homr.onnx_providers import cuda_available, coreml_available
print("cuda_available:", cuda_available())
print("coreml_available:", coreml_available())
PY

echo "=== now re-run homr --init to fetch fp32 weights (CPU path) ==="
timeout 20 "$VPY" -m homr.main --init 2>&1 | head -6 || true
echo "(init timed out is OK — GitHub is slow; we will place weights manually)"
