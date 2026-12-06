#!/usr/bin/env python
"""Jianpu (数字简谱) image -> 数字谱 text runner.

This is the external recognizer behind `engine.omr.jianpu.JianpuEngine`. Its
stdout / `--out` file must be our number-text grammar (parsed by
`engine.jianputext`), so a broken recognizer can never feed garbage into the app.

Model: OrpheusNet (MIT, https://github.com/Akane0721/OrpheusNet) pretrained CNN
classifiers for jianpu digits and accidentals. Its shipped layout heuristics
assume the authors' own scans and mis-segment other renderings (spike,
2026-10-13: every note read as rest/dot), while the classifiers themselves are
accurate on tightly cropped symbols. This runner therefore keeps the models and
replaces the layout stage with a connected-component front-end:

    row split -> bar lines -> per-symbol tight crops (digits/accidentals via
    CNN) -> geometry for 附点/八度点/减时线/增时线 -> our 数字谱 tokens

The OrpheusNet checkout is located via ``ORPHEUSNET_DIR`` or
``.scratch/orpheusnet`` next to the repo. Deps: torch, torchvision,
opencv-python, pillow, numpy (music21 not needed anymore).

Usage:
    python tools/jianpu_omr.py --check            # runtime probe (exit 0 = ready)
    python tools/jianpu_omr.py <image> [--out f]  # recognise -> 数字谱 text
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

ORPHEUS_DEFAULT = ROOT / ".scratch" / "orpheusnet"

# OrpheusNet's MiddleNet label set: '(','0'..'7','breath','flat','sharp'
_SKIP_LABELS = {"(", ")", "breath"}


def orpheus_dir() -> Path:
    return Path(os.environ.get("ORPHEUSNET_DIR", str(ORPHEUS_DEFAULT)))


def check() -> tuple[bool, str]:
    d = orpheus_dir()
    if not d.is_dir():
        return False, f"未找到 OrpheusNet 目录：{d}（设置 ORPHEUSNET_DIR）"
    for weight in ("pths/CNN_meta.pth", "pths/CNN_middle.pth"):
        if not (d / weight).exists():
            return False, f"缺少模型权重：{d / weight}"
    missing = []
    for module in ("torch", "torchvision", "cv2", "PIL", "numpy"):
        try:
            __import__(module)
        except Exception:
            missing.append(module)
    if missing:
        return False, f"缺少依赖：{', '.join(missing)}（pip install torch torchvision opencv-python pillow）"
    return True, "ok"


class _Models:
    """OrpheusNet models + helpers, loaded with cwd pinned to its checkout."""

    def __init__(self) -> None:
        self.workdir = orpheus_dir()
        self.cwd = os.getcwd()
        sys.path.insert(0, str(self.workdir))
        os.chdir(self.workdir)
        from imageprocess import image_segmentation  # type: ignore
        from MetaNet import MetaNet  # type: ignore
        from MiddleNet import MiddleNet  # type: ignore
        from utils import LoadModel  # type: ignore

        self.image_segmentation = image_segmentation
        self.MetaNet = MetaNet
        self.MiddleNet = MiddleNet
        self.meta_model, self.middle_model = LoadModel(model_type="CNN")

    def close(self) -> None:
        os.chdir(self.cwd)

    def classify(self, crop) -> str:
        try:
            label = self.MiddleNet(self.middle_model, crop)
        except Exception:
            return "?"
        return str(label)


def _safe_copy(image: Path, into: Path) -> Path:
    """Copy to an ASCII path: cv2.imread cannot open 中文 paths on Windows."""
    dst = into / f"input{image.suffix.lower() or '.png'}"
    shutil.copyfile(image, dst)
    return dst


def _boxes(row):
    import cv2
    import numpy as np

    mask = ((row < 170).astype(np.uint8)) * 255
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    out = []
    for c in contours:
        x, y, w, h = cv2.boundingRect(c)
        if w * h >= 5:
            out.append((x, y, w, h))
    return out


def _key_from_metadata(models: _Models, rows) -> str:
    """Best-effort key from the "1=C" metadata; strict-validated, else C."""
    import re

    for row in rows:
        if row.shape[0] < 12:
            continue
        try:
            key, _ = models.MetaNet(models.meta_model, [row])
        except Exception:
            continue
        key = str(key or "").strip().replace("♭", "b").replace("♯", "#")
        if re.fullmatch(r"[A-G][#b]?", key):
            return key
    return "C"


def _recognize_row(models: _Models, row) -> list[str]:
    """One melody row -> token list (notes/rests and '|' at bar lines)."""
    h, w = row.shape[:2]
    boxes = _boxes(row)
    if not boxes:
        return []
    tall_threshold = max(10, int(0.16 * h))
    bar_lines = [b for b in boxes if b[3] >= 0.5 * h and b[2] <= max(6, int(0.01 * w))]
    rest = [b for b in boxes if b not in bar_lines]
    tall = [b for b in rest if b[3] >= tall_threshold]
    thin = [b for b in rest if b[3] < 0.12 * h and b[2] >= 2 * b[3]]
    dots = [b for b in rest if b[3] < 0.12 * h and b[2] < 2 * b[3]]
    if not tall:
        return []

    # Real digits (near full height) define the note band; boxes outside it are
    # measure-number labels like "(1)" and must not become notes.
    strong = [b for b in tall if b[3] >= 0.30 * h]
    if strong:
        band_top = min(b[1] for b in strong)
        band_bottom = max(b[1] + b[3] for b in strong)
        tall = [b for b in tall
                if b[1] + b[3] > band_top - 3 and b[1] < band_bottom + 3]
    if not tall:
        return []

    labels = {(x, y, bw, bh): models.classify(row[max(0, y - 3):y + bh + 3,
                                                  max(0, x - 3):x + bw + 3])
              for (x, y, bw, bh) in tall}
    band_top = min(b[1] for b in tall)

    # Attach each accidental (sharp/flat) to the nearest digit on its right, and
    # only once — otherwise one sharp can hop onto the next digit as well.
    accidental_of: dict[tuple, str] = {}
    for a in tall:
        if labels.get(a) not in ("sharp", "flat"):
            continue
        ax, ay, aw, ah = a
        best = None
        for d in tall:
            if labels[d] in ("sharp", "flat", "?") or labels[d] in _SKIP_LABELS:
                continue
            dx, dy, dw, dh = d
            if ax + aw <= dx + 3 and not (ay + ah < dy or ay > dy + dh):
                if best is None or abs(dx - ax) < abs(best[0] - ax):
                    best = d
        if best is not None and best not in accidental_of:
            accidental_of[best] = "#" if labels[a] == "sharp" else "b"

    tokens: list[str] = []
    events = sorted(bar_lines + [b for b in tall if labels[b] not in _SKIP_LABELS],
                    key=lambda b: b[0])
    for box in events:
        if box in bar_lines:
            if tokens and tokens[-1] != "|":
                tokens.append("|")
            continue
        d = box
        dx, dy, dw, dh = d
        label = labels[d]
        if label in ("sharp", "flat") or label == "?":
            continue
        acc = accidental_of.get(d, "")
        up = down = aug = 0
        for dot in dots:
            cx = dot[0] + dot[2] / 2
            cy = dot[1] + dot[3] / 2
            if dx - 0.3 * dw <= cx <= dx + 1.3 * dw:
                if cx > dx + 0.55 * dw and dy - 0.7 * dh <= cy <= dy + 0.7 * dh:
                    aug = 1                        # 附点（数字右侧）
                elif cy < dy:
                    up += 1                        # 高八度点
                elif cy > dy + dh:
                    down += 1                      # 低八度点
        underlines = dashes = 0
        for ln in thin:
            lx, ly, lw, lh = ln
            cy = ly + lh / 2
            if cy < band_top - 1.2 * dh:           # 连音线/连结线 above the notes
                continue
            if (dy - 1.2 * dh <= cy <= dy + dh
                    and dx + 0.4 * dw <= lx <= dx + 2.6 * dw and lw <= dw * 2.5):
                dashes += 1                        # 增时线
                continue
            if cy > dy + dh * 0.5 and lx <= dx + dw and lx + lw >= dx:
                underlines += 1                    # 减时线
        token = f"{acc}{label}"
        layer = up - down
        if layer > 0:
            token = "【" * layer + token + "】" * layer
        elif layer < 0:
            token = "(" * -layer + token + ")" * -layer
        token += "～" * dashes + "_" * min(underlines, 3) + ("·" if aug else "")
        tokens.append(token)
    return tokens


def recognize_image(image: Path) -> str:
    models = _Models()
    try:
        rows = models.image_segmentation(str(image))
        rows = [r for r in rows if r.shape[0] >= 16 and r.shape[1] >= 40]
        melody_rows, metadata_rows = [], []
        for row in rows:
            boxes = _boxes(row)
            h, w = row.shape[:2]
            has_barline = any(b[3] >= 0.5 * h and b[2] <= max(6, int(0.01 * w))
                              for b in boxes)
            tall = sum(1 for b in boxes if b[3] >= max(10, int(0.16 * h)))
            if has_barline or tall >= 2:
                melody_rows.append(row)
            else:
                metadata_rows.append(row)
        key = _key_from_metadata(models, metadata_rows + rows)
        lines = []
        for row in melody_rows:
            toks = _recognize_row(models, row)
            if toks:
                lines.append(" ".join(toks))
        header = f"1={key} 4/4"
        # join systems with a bar so the two lines never merge measures silently
        body = " | ".join(lines) if lines else ""
        return "\n".join([header, body]).strip()
    finally:
        models.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", nargs="?", help="简谱图片（png/jpg）")
    parser.add_argument("--out", default="", help="文本输出路径")
    parser.add_argument("--check", action="store_true", help="仅检查运行时就绪")
    args = parser.parse_args()

    if args.check:
        ok, why = check()
        print(why)
        return 0 if ok else 2
    if not args.image:
        parser.error("需要图片路径（或 --check）")

    ok, why = check()
    if not ok:
        print(f"简谱识别运行时未就绪：{why}", file=sys.stderr)
        return 2
    image = Path(args.image).resolve()
    if not image.is_file():
        print(f"图片不存在：{image}", file=sys.stderr)
        return 2
    if image.suffix.lower() in (".pdf",):
        print("简谱识别目前只支持图片（png/jpg），不支持 PDF", file=sys.stderr)
        return 2

    try:
        with tempfile.TemporaryDirectory(prefix="jianpu_omr_") as td:
            text = recognize_image(_safe_copy(image, Path(td)))
    except Exception as exc:  # keep stderr readable for the adapter error card
        print(f"简谱识别失败：{type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
