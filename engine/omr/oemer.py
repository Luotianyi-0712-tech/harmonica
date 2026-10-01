"""oemer adapter — end-to-end deep-learning OMR (2xUNet + classifier).

oemer's CLI writes a ``.musicxml`` next to the input (or to a chosen path). Like
homr we shell out so the heavy runtime stays out of the web process. Command is
overridable via ``OEMER_CMD``.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from .base import OMREngine, OMREngineUnavailable, OMRRecognitionError, OMRResult


def _looks_like_musicxml(data: bytes) -> bool:
    head = data.lstrip()[:200].lower()
    return b"<score-partwise" in head or b"<score-timewise" in head


class OemerEngine(OMREngine):
    name = "oemer"
    media = "any"

    def __init__(self, command: str | None = None):
        self.command = command or os.environ.get("OEMER_CMD") or "oemer"

    def available(self) -> bool:
        exe = self.command.split()[0]
        if shutil.which(exe):
            return True
        try:  # pragma: no cover - depends on environment
            import oemer  # noqa: F401
            return True
        except Exception:
            return False

    def recognize(self, data: bytes, *, filename: str = "",
                  hint: str = "") -> OMRResult:
        if not self.available():
            raise OMREngineUnavailable("oemer is not installed (pip install oemer)")
        suffix = Path(filename or "score.png").suffix or ".png"
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / f"input{suffix}"
            src.write_bytes(data)
            cmd = [*self.command.split(), str(src)]
            try:
                proc = subprocess.run(cmd, capture_output=True, timeout=600,
                                      cwd=td)
            except (OSError, subprocess.TimeoutExpired) as exc:
                raise OMRRecognitionError(f"oemer failed to run: {exc}") from exc

            # oemer drops input.musicxml alongside the input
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
                         source=filename, engine_version=_version())


def _version() -> str:
    try:
        import oemer  # pragma: no cover
        return str(getattr(oemer, "__version__", ""))
    except Exception:
        return ""
