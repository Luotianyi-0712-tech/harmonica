"""oemer adapter — end-to-end deep-learning OMR (2xUNet + classifier).

**Status: broken on this deployment.** oemer 0.1.8's ONNX models are rejected by
onnxruntime 1.30 with ``ConvTranspose Attribute pads must not contain negative
values`` at session creation, so recognition fails before any pixel is read.
The adapter is kept (rather than deleted) so the failure is explainable and so
``OEMER_ALLOW_BROKEN=1`` can re-test it once the runtime is pinned.

It is never part of the default chain (see :mod:`engine.omr.registry`).
"""
from __future__ import annotations

import os
from pathlib import Path

from . import preprocess
from .base import (OMREngine, OMREngineUnavailable, OMRRecognitionError,
                   OMRResult, command_available, env_float, run_tool,
                   tool_available, tool_command)

ONNX_FAILURE = "ConvTranspose"


def _looks_like_musicxml(data: bytes) -> bool:
    head = data.lstrip()[:400].lower()
    return b"<score-partwise" in head or b"<score-timewise" in head


class OemerEngine(OMREngine):
    name = "oemer"
    media = "image"
    notation = "staff"
    status = "broken"
    timeout = 300.0

    def __init__(self, command: str | None = None, timeout: float | None = None):
        self.command = command or os.environ.get("OEMER_CMD")
        self.timeout = timeout or env_float("OEMER_TIMEOUT", 300.0)

    def _cmd(self) -> list[str]:
        if self.command:
            return self.command.split()
        return tool_command("oemer", "oemer")

    def available(self) -> bool:
        if os.environ.get("OEMER_ALLOW_BROKEN") != "1":
            return False
        if self.command:
            return command_available(self.command)
        return tool_available("oemer", "oemer", "oemer")

    def recognize(self, data: bytes, *, filename: str = "", hint: str = "",
                  page: int = 1, cancel_event=None) -> OMRResult:
        if not self.available():
            raise OMREngineUnavailable(
                "oemer 已知不可用（onnxruntime 1.30 无法加载其模型）")
        prepared = preprocess.prepare(data, filename, page=page)
        with preprocess.ascii_tempdir("oemer_") as td:
            src = preprocess.copy_to_temp(prepared.png, ".png", td)
            cmd = [*self._cmd(), str(src)]
            proc = run_tool(cmd, timeout=self.timeout, cwd=td,
                            cancel_event=cancel_event)
            if proc.cancelled:
                raise OMRRecognitionError("识别已取消")
            if proc.timed_out:
                raise OMRRecognitionError(f"oemer 超时（>{self.timeout:.0f}s）")
            produced = sorted(Path(td).glob("*.musicxml"))
            musicxml = produced[0].read_bytes() if produced else b""
            if not _looks_like_musicxml(musicxml) and proc.stdout \
                    and _looks_like_musicxml(proc.stdout):
                musicxml = proc.stdout
            if not _looks_like_musicxml(musicxml):
                err = proc.error_text()
                if ONNX_FAILURE in err:
                    raise OMRRecognitionError(
                        "oemer 的 ONNX 模型与当前 onnxruntime 不兼容，已跳过")
                raise OMRRecognitionError(
                    f"oemer 没有产出 MusicXML：{err or '未知错误'}")
        return OMRResult(musicxml=musicxml, engine=self.name, source=filename,
                         page=prepared.page, pages=prepared.pages)
