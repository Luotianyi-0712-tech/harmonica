"""oemer adapter — end-to-end deep-learning OMR (2xUNet + classifier).

oemer's CLI writes a ``.musicxml`` next to the input (same ``<stem>.musicxml``
convention as homr). We shell out so the heavy runtime stays out of the web
process. Command is overridable via ``OEMER_CMD``; resolution is PATH -> venv
sibling -> ``-m oemer`` so it works when the app runs in a venv not on ``PATH``.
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


class OemerEngine(OMREngine):
    name = "oemer"
    media = "any"

    def __init__(self, command: str | None = None):
        self.command = command or os.environ.get("OEMER_CMD")

    def _cmd(self) -> list[str]:
        if self.command:
            return self.command.split()
        return tool_command("oemer", "oemer")

    def available(self) -> bool:
        name = self.command.split()[0] if self.command else "oemer"
        return tool_available(name, "oemer", "oemer")

    def recognize(self, data: bytes, *, filename: str = "",
                  hint: str = "") -> OMRResult:
        if not self.available():
            raise OMREngineUnavailable("oemer is not installed (pip install oemer)")
        suffix = Path(filename or "score.png").suffix or ".png"
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / f"input{suffix}"
            src.write_bytes(data)
            cmd = [*self._cmd(), str(src)]
            try:
                proc = subprocess.run(cmd, capture_output=True, timeout=900,
                                      cwd=td)
            except (OSError, subprocess.TimeoutExpired) as exc:
                raise OMRRecognitionError(f"oemer failed to run: {exc}") from exc

            produced = sorted(Path(td).glob("*.musicxml"))
            musicxml = produced[0].read_bytes() if produced else b""
            if not _looks_like_musicxml(musicxml) and proc.stdout and \
                    _looks_like_musicxml(proc.stdout):
                musicxml = proc.stdout
            if not _looks_like_musicxml(musicxml):
                err = (proc.stderr or b"").decode("utf-8", "replace")[:400]
                raise OMRRecognitionError(
                    f"oemer produced no MusicXML: {err or 'unknown error'}")
        return OMRResult(musicxml=musicxml, engine=self.name,
                         source=filename)
