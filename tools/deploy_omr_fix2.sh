#!/usr/bin/env bash
cd "/home/luo/Desktop/新建文件夹" || exit 1
VPY=".venv/bin/python"
echo "=== force-reinstall CPU onnxruntime ==="
"$VPY" -m pip install --force-reinstall --no-deps "onnxruntime==1.30.0" 2>&1 | tail -4
echo "=== verify ==="
"$VPY" - <<'PY'
import onnxruntime as ort
print("ort", ort.__version__)
print("providers:", ort.get_available_providers())
from homr.onnx_providers import cuda_available, coreml_available
print("cuda_available:", cuda_available())
print("coreml_available:", coreml_available())
PY
