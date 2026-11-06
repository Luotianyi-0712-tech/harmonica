"""homr adapter — deep-learning OMR (opencv + ONNX), good on photos and scans.

homr 0.7.x CLI contract (verified against ``homr --help`` and ``homr/main.py``):
    homr <image>            # positional input, writes <image_stem>.musicxml
                            # *next to the input*, via replace_extension()
There is no ``-o`` flag; output is always ``<stem>.musicxml`` beside the input.
First run downloads ONNX weights automatically (``homr --init`` pre-fetches).
We shell out so the ONNX runtime stays out of the web process. The command is
overridable via ``HOMR_CMD``.

Command resolution (PATH -> venv sibling -> ``-m homr.main``) handles servers
where the app runs in a venv whose ``bin`` is not on ``PATH``.
"""
from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path

from .base import (OMREngine, OMREngineUnavailable, OMRRecognitionError,
                   OMRResult, tool_available, tool_command)


def _looks_like_musicxml(data: bytes) -> bool:
    head = data.lstrip()[:200].lower()
    return b"<score-partwise" in head or b"<score-timewise" in head


class HomrEngine(OMREngine):
    name = "homr"
    media = "any"

    def __init__(self, command: str | None = None):
        self.command = command or os.environ.get("HOMR_CMD")

    def _cmd(self) -> list[str]:
        if self.command:
            return self.command.split()
        return tool_command("homr", "homr.main")

    def available(self) -> bool:
        if self.command:
            return tool_available(self.command.split()[0], "homr.main", "homr")
        return tool_available("homr", "homr.main", "homr")

    def recognize(self, data: bytes, *, filename: str = "",
                  hint: str = "") -> OMRResult:
        if not self.available():
            raise OMREngineUnavailable("homr is not installed (pip install homr)")
        suffix = Path(filename or "score.png").suffix or ".png"
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / f"input{suffix}"
            src.write_bytes(data)
            out = src.with_suffix(".musicxml")   # homr writes next to the input
            cmd = [*self._cmd(), str(src)]
            try:
                proc = subprocess.run(cmd, capture_output=True, timeout=900,
                                      cwd=td)
            except (OSError, subprocess.TimeoutExpired) as exc:
                raise OMRRecognitionError(f"homr failed to run: {exc}") from exc

            musicxml = out.read_bytes() if out.exists() else b""
            if not _looks_like_musicxml(musicxml) and proc.stdout and \
                    _looks_like_musicxml(proc.stdout):
                musicxml = proc.stdout
            if not _looks_like_musicxml(musicxml):
                err = (proc.stderr or b"").decode("utf-8", "replace")[:400]
                raise OMRRecognitionError(
                    f"homr produced no MusicXML: {err or 'unknown error'}")
        return OMRResult(musicxml=musicxml, engine=self.name,
                         source=filename, engine_version="0.7")
