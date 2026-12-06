#!/usr/bin/env bash
# Diagnose what homr wants: GPU? onnx runtime providers? which weight paths?
cd "/home/luo/Desktop/新建文件夹" || exit 1
VPY=".venv/bin/python"

echo "=== GPU ==="
nvidia-smi -L 2>&1 | head -3 || echo "no nvidia-smi"

echo "=== onnxruntime providers ==="
"$VPY" - <<'PY'
try:
    import onnxruntime as ort
    print("ort", ort.__version__)
    print("providers:", ort.get_available_providers())
except Exception as e:
    print("ort err:", e)
PY

echo "=== homr weight paths wanted ==="
"$VPY" - <<'PY'
import os
from homr.segmentation.config import segnet_path_onnx, segnet_path_onnx_fp16
from homr.transformer.configs import default_config
fp = default_config.filepaths
paths = {
    "segnet_fp32": segnet_path_onnx,
    "segnet_fp16": segnet_path_onnx_fp16,
    "encoder_fp32": fp.encoder_path,
    "encoder_fp16": fp.encoder_path_fp16,
    "decoder_fp32": fp.decoder_path,
    "decoder_fp16": fp.decoder_path_fp16,
}
for k, v in paths.items():
    print(f"{'EXISTS' if os.path.exists(v) else 'MISSING':7} {k}: {v}")
PY

echo "=== cuda_available() ==="
"$VPY" - <<'PY'
try:
    from homr.onnx_providers import cuda_available, coreml_available
    print("cuda_available:", cuda_available())
    print("coreml_available:", coreml_available())
except Exception as e:
    print("err:", e)
PY
