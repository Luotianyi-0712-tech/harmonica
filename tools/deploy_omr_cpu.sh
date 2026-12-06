#!/usr/bin/env bash
# Force homr onto CPU: drop the GPU build of onnxruntime so cuda_available()
# returns False on this CPU-only box. homr then wants fp32 weights (which we
# already have) and runs on CPUExecutionProvider.
cd "/home/luo/Desktop/新建文件夹" || exit 1
VPY=".venv/bin/python"

echo "=== --gpu arg choices ==="
grep -nA3 '"--gpu"' .venv/lib/python3.12/site-packages/homr/main.py | head -8

echo "=== onnxruntime before ==="
"$VPY" -m pip list 2>/dev/null | grep -i onnx

echo "=== remove GPU build, keep CPU ==="
"$VPY" -m pip uninstall -y onnxruntime-gpu 2>&1 | tail -3
# ensure a CPU onnxruntime is present
"$VPY" - <<'PY'
try:
    import onnxruntime as ort
    print("onnxruntime", ort.__version__, ort.get_available_providers())
except Exception as e:
    print("onnxruntime MISSING, will reinstall CPU:", e)
PY

echo "=== cuda_available() after ==="
"$VPY" - <<'PY'
from homr.onnx_providers import cuda_available, coreml_available
print("cuda_available:", cuda_available())
print("coreml_available:", coreml_available())
PY

echo "=== weights homr now wants (fp32 only when CPU) ==="
"$VPY" - <<'PY'
import os
from homr.segmentation.config import segnet_path_onnx
from homr.transformer.configs import default_config
fp = default_config.filepaths
for k, v in {"segnet": segnet_path_onnx, "encoder": fp.encoder_path, "decoder": fp.decoder_path}.items():
    print(f"{'EXISTS' if os.path.exists(v) else 'MISSING':7} {k}: {os.path.basename(v)}")
PY
