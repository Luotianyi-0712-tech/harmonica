"""Audiveris adapter — Java OMR, best on clean printed/vector PDFs.

Opt-in only: it needs Java 17, ships under AGPL v3 (so it must stay a separate
process, never linked into the app), and it rejects scans below its resolution
floor — the published benchmark shows only 29 % of SMB pages accepted, rising to
78 % once inputs are upscaled, which :mod:`engine.omr.preprocess` now does.

Correct batch invocation (verified against the Audiveris Handbook, "Command line
interface")::

    audiveris -batch -transcribe -export -output <dir> -sheets N <input>

Two details the v1 adapter got wrong and this one fixes:

* ``-transcribe`` is mandatory — without it the book is loaded but never
  recognised, so ``-export`` writes nothing.
* ``-export`` writes **``.mxl``** (compressed MusicXML), not ``.musicxml``.
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

from . import preprocess
from .base import (OMREngine, OMREngineUnavailable, OMRRecognitionError,
                   OMRResult, OMRTimeoutError, env_float, run_tool)


def _looks_like_musicxml(data: bytes) -> bool:
    head = data.lstrip()[:400].lower()
    return b"<score-partwise" in head or b"<score-timewise" in head


def _read_mxl(path: Path) -> bytes:
    """Read a compressed MusicXML (``.mxl`` is a zip containing score.xml)."""
    import zipfile

    try:
        with zipfile.ZipFile(path) as zf:
            names = [n for n in zf.namelist() if n.lower().endswith(".xml")]
            preferred = [n for n in names if "score" in n.lower()] or names
            if preferred:
                return zf.read(preferred[0])
    except (OSError, zipfile.BadZipFile):
        return b""
    return b""


class AudiverisEngine(OMREngine):
    name = "audiveris"
    media = "any"
    notation = "staff"
    status = "ok"
    timeout = 300.0

    def __init__(self, command: str | None = None, timeout: float | None = None):
        self.command = command or os.environ.get("AUDIVERIS_CMD") or "audiveris"
        self.timeout = timeout or env_float("AUDIVERIS_TIMEOUT", 300.0)

    def available(self) -> bool:
        exe = self.command.split()[0]
        return shutil.which(exe) is not None

    def recognize(self, data: bytes, *, filename: str = "", hint: str = "",
                  page: int = 1, cancel_event=None) -> OMRResult:
        if not self.available():
            raise OMREngineUnavailable(
                "Audiveris 未安装（需 Java 17 + AGPL 发行包，并把 audiveris 放进 PATH）")
        prepared = preprocess.prepare(data, filename, page=page)
        suffix = ".pdf" if prepared.source == "pdf" else ".png"
        payload = data if suffix == ".pdf" else prepared.png

        with preprocess.ascii_tempdir("audiveris_") as td:
            src = preprocess.copy_to_temp(payload, suffix, td)
            outdir = Path(td) / "out"
            outdir.mkdir()
            cmd = [*self.command.split(), "-batch", "-transcribe", "-export",
                   "-output", str(outdir), "-sheets", str(prepared.page),
                   str(src)]
            proc = run_tool(cmd, timeout=self.timeout, cwd=td,
                            cancel_event=cancel_event)
            if proc.cancelled:
                raise OMRRecognitionError("识别已取消")
            if proc.timed_out:
                raise OMRTimeoutError(f"Audiveris 超时（>{self.timeout:.0f}s）")

            musicxml = b""
            for path in sorted(outdir.glob("*.mxl")):
                musicxml = _read_mxl(path)
                if musicxml:
                    break
            if not musicxml:
                for path in sorted(outdir.glob("*.musicxml")):
                    musicxml = path.read_bytes()
                    if _looks_like_musicxml(musicxml):
                        break
            if not _looks_like_musicxml(musicxml):
                err = proc.error_text()
                raise OMRRecognitionError(
                    f"Audiveris 没有产出 MusicXML：{err or '未知错误'}\n"
                    "（常见原因：分辨率过低被拒，或该页没有可识别谱表）")

        return OMRResult(musicxml=musicxml, engine=self.name, source=filename,
                         page=prepared.page, pages=prepared.pages)
