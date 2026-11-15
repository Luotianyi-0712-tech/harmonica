"""homr adapter — deep-learning OMR (opencv + ONNX), good on photos and scans.

homr 0.7.x CLI contract (verified against ``homr --help`` and ``homr/main.py``):
    homr <image>            # positional input, writes <image_stem>.musicxml
                            # *next to the input*, via replace_extension()
There is no ``-o`` flag; output is always ``<stem>.musicxml`` beside the input.

homr only accepts raster images (``cv2.imread``): a PDF is rendered to PNG at
300 dpi by :mod:`engine.omr.preprocess` first, which is what makes "upload a
PDF" work at all. The image then goes through the same normalisation
(EXIF/deskew/scale) that classification uses.

First run downloads ONNX weights automatically (``homr --init`` pre-fetches).
We shell out so the ONNX runtime stays out of the web process. The command is
overridable via ``HOMR_CMD`` and the per-page budget via ``HOMR_TIMEOUT``.

A timeout keeps whatever MusicXML homr managed to write (``partial=True``):
half a score that the user can correct beats a blank error card.
"""
from __future__ import annotations

import os
from pathlib import Path

from . import preprocess
from .base import (OMREngine, OMREngineUnavailable, OMRRecognitionError,
                   OMRResult, OMRTimeoutError, command_available, env_float,
                   run_tool, tool_available, tool_command)


def _looks_like_musicxml(data: bytes) -> bool:
    head = data.lstrip()[:400].lower()
    return b"<score-partwise" in head or b"<score-timewise" in head


class HomrEngine(OMREngine):
    name = "homr"
    media = "any"          # images natively; PDF via preprocess rendering
    notation = "staff"
    status = "ok"
    #: First-run ONNX warm-up and dense multi-system pages routinely exceed
    #: 180 s on this 4-core host (measured 169–220 s in the v3 P0 benchmark).
    #: 420 s keeps the timeout useful without turning a slow page into a
    #: spurious "No staffs found" error; override with ``HOMR_TIMEOUT``.
    timeout = 420.0

    def __init__(self, command: str | None = None, timeout: float | None = None):
        self.command = command or os.environ.get("HOMR_CMD")
        self.timeout = timeout or env_float("HOMR_TIMEOUT", 420.0)

    def _cmd(self) -> list[str]:
        if self.command:
            return self.command.split()
        return tool_command("homr", "homr.main")

    def available(self) -> bool:
        if self.command:
            return command_available(self.command)
        return tool_available("homr", "homr.main", "homr")

    def recognize(self, data: bytes, *, filename: str = "", hint: str = "",
                  page: int = 1, cancel_event=None) -> OMRResult:
        if not self.available():
            raise OMREngineUnavailable("homr 未安装（pip install homr）")
        prepared = preprocess.prepare(data, filename, page=page)
        warnings = list(prepared.warnings)
        if prepared.rotation:
            warnings.append(f"已自动去倾斜 {prepared.rotation:+.1f}°")
        if prepared.source == "pdf":
            warnings.append(
                f"PDF 第 {prepared.page}/{prepared.pages} 页已按 300dpi 渲染")

        with preprocess.ascii_tempdir("homr_") as td:
            src = preprocess.copy_to_temp(prepared.png, ".png", td)
            out = src.with_suffix(".musicxml")   # homr writes next to the input
            cmd = [*self._cmd(), str(src)]
            env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
            proc = run_tool(cmd, timeout=self.timeout, cwd=td, env=env,
                            cancel_event=cancel_event)

            musicxml = out.read_bytes() if out.exists() else b""
            if not _looks_like_musicxml(musicxml) and proc.stdout \
                    and _looks_like_musicxml(proc.stdout):
                musicxml = proc.stdout

            if proc.cancelled:
                raise OMRRecognitionError("识别已取消")
            if proc.timed_out:
                if _looks_like_musicxml(musicxml):
                    warnings.append(
                        f"homr 超时（>{self.timeout:.0f}s），已保留部分识别结果")
                    return OMRResult(musicxml=musicxml, engine=self.name,
                                     source=filename, warnings=warnings,
                                     partial=True, page=prepared.page,
                                     pages=prepared.pages,
                                     engine_version="0.7")
                raise OMRTimeoutError(
                    f"五线谱识别超时（>{self.timeout:.0f}s），"
                    "请裁切单页或换更清晰的图")

            if not _looks_like_musicxml(musicxml):
                err = proc.error_text()
                if "not supported" in err.lower():
                    raise OMRRecognitionError(
                        "homr 只接受图片（JPG/PNG）；PDF 渲染失败：" + err)
                raise OMRRecognitionError(
                    f"homr 没有产出 MusicXML：{err or '未知错误'}")

        return OMRResult(musicxml=musicxml, engine=self.name, source=filename,
                         warnings=warnings, page=prepared.page,
                         pages=prepared.pages, engine_version="0.7",
                         meta={"rotation": prepared.rotation,
                               "scale": prepared.scale})
