"""Jianpu (数字简谱) adapter — numbered-notation recognition via an external runner.

Staff engines (homr / oemer / audiveris) cannot read 数字简谱; this adapter
shells out to a dedicated runner that outputs our 数字谱 text (the grammar
parsed by :mod:`engine.jianputext`). Runner contract::

    <cmd> <image> [--out <text>] [--json <meta.json>] [--page N]
    <cmd> --check                  # exit 0 when the model/runtime is present

Engine selection (``JIANPU_OMR_ENGINE``):

* ``rapid`` (default) — ``tools/jianpu_omr_rapid.py``: RapidOCR detection +
  geometry for octave dots / dots / beams / dashes + music-theory constraints.
  No torch, ~4 s/page, and it degrades to a *correctable text* rather than
  nonsense.
* ``orpheus`` — ``tools/jianpu_omr.py``: the OrpheusNet CNN classifier. Kept as
  an experimental backend because its layout heuristics were tuned on the
  authors' own scans.

Command override: ``JIANPU_OMR_CMD``. The produced text is validated through
``engine.jianputext.parse_number_text``; when validation fails the text is still
returned (``partial=True``) so the user can edit it instead of seeing a blank
error card.
"""
from __future__ import annotations

import json
import os
import shlex
import shutil
import sys
from pathlib import Path

from . import preprocess
from .base import (OMREngine, OMREngineUnavailable, OMRRecognitionError,
                   OMRResult, OMRTimeoutError, env_float, run_tool)

ROOT = Path(__file__).resolve().parent.parent.parent
_TOOLS = ROOT / "tools"
DEFAULT_SCRIPTS = {
    "rapid": _TOOLS / "jianpu_omr_rapid.py",
    "orpheus": _TOOLS / "jianpu_omr.py",
}


def _split_command(command: str) -> list[str]:
    """Split a ``JIANPU_OMR_CMD`` string, keeping Windows backslash paths intact.

    ``shlex.split`` in posix mode eats backslashes (``C:\\venv\\python.exe``
    becomes ``C:venvpython.exe``); on Windows we keep the tokens and only strip
    surrounding quotes.
    """
    if os.name != "nt":
        return shlex.split(command)
    parts = shlex.split(command, posix=False)
    out = []
    for p in parts:
        if len(p) >= 2 and p[0] == p[-1] and p[0] in "\"'":
            p = p[1:-1]
        out.append(p)
    return out


class JianpuEngine(OMREngine):
    name = "jianpu"
    media = "image"
    notation = "jianpu"
    status = "ok"
    timeout = 180.0

    def __init__(self, command: str | None = None, backend: str | None = None,
                 timeout: float | None = None):
        self.command = command or os.environ.get("JIANPU_OMR_CMD")
        self.backend = (backend or os.environ.get("JIANPU_OMR_ENGINE")
                        or "rapid").strip().lower()
        if self.backend not in DEFAULT_SCRIPTS:
            self.backend = "rapid"
        self.timeout = timeout or env_float("JIANPU_TIMEOUT", 180.0)
        self._available: bool | None = None

    # -- command ---------------------------------------------------------
    def script(self) -> Path:
        return DEFAULT_SCRIPTS[self.backend]

    def _cmd(self) -> list[str]:
        if self.command:
            return _split_command(self.command)
        return [sys.executable, str(self.script())]

    def available(self) -> bool:
        """Cached probe: the runner imports torch/onnx, so probing is not free."""
        if self._available is None:
            self._available = self._probe()
        return self._available

    def _probe(self) -> bool:
        cmd = self._cmd()
        if not cmd:
            return False
        exe = cmd[0]
        if exe != sys.executable and not (shutil.which(exe) or Path(exe).exists()):
            return False
        if not self.command and not self.script().exists():
            return False
        proc = run_tool([*cmd, "--check"], timeout=60)
        return proc.returncode == 0

    # -- recognition -----------------------------------------------------
    def recognize(self, data: bytes, *, filename: str = "", hint: str = "",
                  page: int = 1, cancel_event=None) -> OMRResult:
        if not self.available():
            raise OMREngineUnavailable(
                "简谱识别引擎未就绪（检查 rapidocr / tools/jianpu_omr_rapid.py）")
        # Numbered notation has its own height-band preprocessing; the staff
        # path keeps using preprocess.prepare() unchanged.
        prepare = getattr(preprocess, "prepare_jianpu", preprocess.prepare)
        prepared = prepare(data, filename, page=page)
        warnings = list(prepared.warnings)
        env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
        with preprocess.ascii_tempdir("jianpu_") as td:
            src = preprocess.copy_to_temp(prepared.png, ".png", td)
            text_out = src.with_suffix(".jianpu.txt")
            json_out = src.with_suffix(".jianpu.json")
            cmd = [*self._cmd(), str(src), "--out", str(text_out),
                   "--json", str(json_out)]
            proc = run_tool(cmd, timeout=self.timeout, cwd=td, env=env,
                            cancel_event=cancel_event)
            if proc.cancelled:
                raise OMRRecognitionError("简谱识别已取消")
            if proc.timed_out:
                raise OMRTimeoutError(
                    f"简谱识别超时（>{self.timeout:.0f}s），"
                    "请裁切到单行或降低分辨率")

            text = ""
            try:
                text = text_out.read_text("utf-8") if text_out.exists() else ""
            except (OSError, UnicodeDecodeError):
                text = ""
            if not text and proc.stdout:
                text = proc.stdout.decode("utf-8", "replace")
            text = text.strip()

            meta: dict = {}
            if json_out.exists():
                try:
                    meta = json.loads(json_out.read_text("utf-8"))
                except (OSError, ValueError):
                    meta = {}

            if not text:
                err = proc.error_text()
                raise OMRRecognitionError(
                    f"简谱识别没有输出文本（退出码 {proc.returncode}）："
                    f"{err or '未知错误'}")

        warnings.extend(meta.get("warnings") or [])
        low = list(meta.get("low_confidence") or [])

        from ..jianputext import parse_number_text
        partial = False
        try:
            score = parse_number_text(text)
            if not score.voices[0].notes:
                warnings.append("简谱文本解析后没有音符，请直接在文本框里修改")
                partial = True
        except Exception as exc:  # noqa: BLE001 - a broken model must not 500
            warnings.append(f"简谱文本解析失败，已保留可编辑文本：{exc}")
            partial = True

        return OMRResult(musicxml=b"", engine=self.name, source=filename,
                         text=text, notation="jianpu", partial=partial,
                         page=prepared.page, pages=prepared.pages,
                         warnings=warnings, low_confidence=low,
                         engine_version=str(meta.get("version", "rapid-1")),
                         meta=meta)
