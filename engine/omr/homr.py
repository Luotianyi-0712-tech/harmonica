"""homr adapter — deep-learning OMR (improved oemer), good on photos.

homr ships a console entry point and a Python package. We drive the CLI so the
heavy TensorFlow runtime stays out of the web process; if the CLI is absent we
fall back to the importable API. The exact command is overridable via the
``HOMR_CMD`` environment variable for deployment flexibility.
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


class HomrEngine(OMREngine):
    name = "homr"
    media = "any"

    def __init__(self, command: str | None = None):
        self.command = command or os.environ.get("HOMR_CMD") or "homr"

    def available(self) -> bool:
        exe = self.command.split()[0]
        if shutil.which(exe):
            return True
        try:  # pragma: no cover - depends on environment
            import homr  # noqa: F401
            return True
        except Exception:
            return False

    def recognize(self, data: bytes, *, filename: str = "",
                  hint: str = "") -> OMRResult:
        if not self.available():
            raise OMREngineUnavailable("homr is not installed (pip install homr)")
        suffix = Path(filename or "score.png").suffix or ".png"
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / f"input{suffix}"
            src.write_bytes(data)
            out = Path(td) / "out.musicxml"
            cmd = [*self.command.split(), str(src), "-o", str(out)]
            try:
                proc = subprocess.run(cmd, capture_output=True, timeout=600)
            except (OSError, subprocess.TimeoutExpired) as exc:
                raise OMRRecognitionError(f"homr failed to run: {exc}") from exc

            musicxml = b""
            if out.exists():
                musicxml = out.read_bytes()
            elif proc.stdout and _looks_like_musicxml(proc.stdout):
                musicxml = proc.stdout
            if not _looks_like_musicxml(musicxml):
                err = (proc.stderr or b"").decode("utf-8", "replace")[:400]
                raise OMRRecognitionError(
                    f"homr produced no MusicXML: {err or 'unknown error'}")
        return OMRResult(musicxml=musicxml, engine=self.name,
                         source=filename, engine_version=_version())


def _version() -> str:
    try:
        import homr  # pragma: no cover
        return str(getattr(homr, "__version__", ""))
    except Exception:
        return ""
