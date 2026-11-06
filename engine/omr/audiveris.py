"""Audiveris adapter — Java OMR, best on clean printed/vector PDFs.

Audiveris runs as a batch CLI (``audiveris -batch -export -output <dir> <in>``)
and writes ``.musicxml`` into the output directory. It is the strongest free
option for well-engraved PDFs but drops off sharply on scans. Command is
overridable via ``AUDIVERIS_CMD``.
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


class AudiverisEngine(OMREngine):
    name = "audiveris"
    media = "any"

    def __init__(self, command: str | None = None):
        self.command = command or os.environ.get("AUDIVERIS_CMD") or "audiveris"

    def available(self) -> bool:
        exe = self.command.split()[0]
        return shutil.which(exe) is not None

    def recognize(self, data: bytes, *, filename: str = "",
                  hint: str = "") -> OMRResult:
        if not self.available():
            raise OMREngineUnavailable(
                "Audiveris is not installed (install the Java CLI and put "
                "'audiveris' on PATH)")
        suffix = Path(filename or "score.pdf").suffix or ".pdf"
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / f"input{suffix}"
            src.write_bytes(data)
            outdir = Path(td) / "out"
            outdir.mkdir()
            cmd = [*self.command.split(), "-batch", "-export",
                   "-output", str(outdir), str(src)]
            try:
                proc = subprocess.run(cmd, capture_output=True, timeout=900)
            except (OSError, subprocess.TimeoutExpired) as exc:
                raise OMRRecognitionError(
                    f"Audiveris failed to run: {exc}") from exc

            produced = sorted(outdir.glob("*.musicxml"))
            musicxml = produced[0].read_bytes() if produced else b""
            if not _looks_like_musicxml(musicxml):
                err = (proc.stderr or b"").decode("utf-8", "replace")[:400]
                raise OMRRecognitionError(
                    f"Audiveris produced no MusicXML: {err or 'unknown error'}")
        return OMRResult(musicxml=musicxml, engine=self.name,
                         source=filename)
