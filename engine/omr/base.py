"""OMR engine abstraction: recognise a score image/PDF into MusicXML or 数字谱.

Several interchangeable optical-music-recognition engines sit behind one
interface so the web layer can offer them all and fall back gracefully. Staff
engines produce MusicXML (the staff-notation source of truth); the jianpu engine
produces our 数字谱 text (parsed by :mod:`engine.jianputext`).

Real engines invoke heavyweight external tools that may not be installed on a
given deployment. Each adapter therefore exposes ``available()`` / ``status``
and raises :class:`OMREngineUnavailable` when its tool is missing, letting the
registry walk a fallback chain instead of failing hard.

Time and cancellation: every subprocess runs through :func:`run_tool`, which
enforces the adapter's ``timeout`` and polls the optional ``cancel_event`` so a
cancelled job stops the child process instead of leaving it running.
"""
from __future__ import annotations

import os
import subprocess
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field


class OMRError(Exception):
    """Base class for OMR failures."""

    code = "ERR_OMR"


class OMREngineUnavailable(OMRError):
    """The engine's backing tool is not installed / not runnable."""

    code = "ERR_OMR_DISABLED"


class OMRRecognitionError(OMRError):
    """The engine ran but could not recognise the input."""

    code = "ERR_OMR"


class OMRTimeoutError(OMRRecognitionError):
    """The engine exceeded its per-page budget."""

    code = "ERR_OMR_TIMEOUT"


@dataclass
class OMRResult:
    """Outcome of one recognition run.

    Staff engines fill ``musicxml``; 数字谱 engines fill ``text`` (our number-tab
    grammar, parsed by :mod:`engine.jianputext`). ``partial`` marks a result that
    is usable but incomplete (e.g. homr timed out after writing a shorter
    MusicXML) so callers can still offer download + correction.
    """

    musicxml: bytes
    engine: str
    source: str = ""                 # input filename
    warnings: list[str] = field(default_factory=list)
    engine_version: str = ""
    text: str = ""                   # 数字谱 text (jianpu engines only)
    notation: str = "staff"          # "staff" | "jianpu"
    partial: bool = False
    page: int = 1
    pages: int = 1
    low_confidence: list[dict] = field(default_factory=list)
    meta: dict = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return bool(self.musicxml or self.text)

    def to_dict(self) -> dict:
        """JSON-friendly summary (MusicXML text included)."""
        return {
            "engine": self.engine,
            "engine_version": self.engine_version,
            "notation": self.notation,
            "partial": self.partial,
            "page": self.page,
            "pages": self.pages,
            "warnings": list(self.warnings),
            "low_confidence": list(self.low_confidence),
            "musicxml": self.musicxml.decode("utf-8", "replace") if self.musicxml else "",
            "text": self.text,
            "meta": dict(self.meta),
        }


class OMREngine(ABC):
    """One recogniser. Subclasses wrap a concrete tool."""

    name: str = "base"
    # preferred media: "image", "pdf", or "any"
    media: str = "any"
    # notation family this engine recognises: "staff" or "jianpu"
    notation: str = "staff"
    # "ok" | "broken" | "missing" — surfaced so the UI can hide dead engines
    status: str = "ok"
    # seconds of wall clock allowed for one page
    timeout: float = 180.0

    @abstractmethod
    def available(self) -> bool:
        """True when the backing tool can run in this environment."""

    @abstractmethod
    def recognize(self, data: bytes, *, filename: str = "", hint: str = "",
                  page: int = 1, cancel_event=None) -> OMRResult:
        """Turn score image/PDF bytes into MusicXML or 数字谱 text.

        Raises :class:`OMREngineUnavailable` when the tool is missing,
        :class:`OMRTimeoutError` on timeout and :class:`OMRRecognitionError`
        when recognition itself fails.
        """

    def describe(self) -> dict:
        return {"name": self.name, "available": self.available(),
                "media": self.media, "notation": self.notation,
                "status": self.status, "timeout": self.timeout}


# ---------------------------------------------------------------------------
# subprocess helper
# ---------------------------------------------------------------------------


@dataclass
class ToolRun:
    returncode: int
    stdout: bytes = b""
    stderr: bytes = b""
    timed_out: bool = False
    cancelled: bool = False

    @property
    def ok(self) -> bool:
        return self.returncode == 0 and not self.timed_out and not self.cancelled

    def error_text(self, limit: int = 400) -> str:
        raw = (self.stderr or b"") + b"\n" + (self.stdout or b"")
        return raw.decode("utf-8", "replace").strip()[:limit]


def run_tool(cmd: list[str], *, timeout: float = 180.0, cwd: str | None = None,
             env: dict | None = None, cancel_event=None) -> ToolRun:
    """Run a helper process with a hard timeout and cooperative cancellation.

    ``subprocess.run(timeout=...)`` cannot be interrupted by a job cancel, so we
    poll. Polling costs ~0.1 s per check, irrelevant next to a 100 s recognition.
    """
    deadline = time.monotonic() + max(1.0, float(timeout))
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, cwd=cwd, env=env)
    except OSError as exc:
        return ToolRun(returncode=127, stderr=str(exc).encode())
    while True:
        if proc.poll() is not None:
            break
        if cancel_event is not None and getattr(cancel_event, "is_set", None) \
                and cancel_event.is_set():
            proc.kill()
            out, err = proc.communicate()
            return ToolRun(proc.returncode or -9, out or b"", err or b"",
                           cancelled=True)
        if time.monotonic() > deadline:
            proc.kill()
            out, err = proc.communicate()
            return ToolRun(proc.returncode or -9, out or b"", err or b"",
                           timed_out=True)
        time.sleep(0.1)
    out, err = proc.communicate()
    return ToolRun(proc.returncode, out or b"", err or b"")


def tool_command(name: str, module: str) -> list[str]:
    """Resolve how to invoke an external OMR tool in this environment.

    Order matters for robustness on servers where the app runs inside a venv
    whose ``bin`` dir is NOT on ``PATH`` (so ``shutil.which(name)`` misses the
    console script):

    1. console script on ``PATH``;
    2. console script next to the running interpreter (the active venv);
    3. ``<this interpreter> -m <module>`` (always works when the package is
       importable here — avoids the bare ``python`` name, absent on Ubuntu).
    """
    import shutil
    import sys
    from pathlib import Path

    if shutil.which(name):
        return [name]
    sibling = Path(sys.executable).resolve().parent / name
    if sibling.exists():
        return [str(sibling)]
    return [sys.executable, "-m", module]


def tool_available(name: str, module: str, import_name: str | None = None) -> bool:
    """True when :func:`tool_command` can run, or the package is importable."""
    import shutil
    import sys
    from pathlib import Path

    if shutil.which(name):
        return True
    if (Path(sys.executable).resolve().parent / name).exists():
        return True
    mod = import_name or module.split(".")[0]
    try:
        __import__(mod)
        return True
    except Exception:
        return False


def command_available(command: str | None) -> bool:
    """Availability of an explicitly configured command string.

    Only the executable is checked: an override such as
    ``HOMR_CMD="/opt/fake/homr"`` must be reported unavailable when that path is
    missing, even though the ``homr`` package itself is importable.
    """
    if not command:
        return False
    import shutil
    from pathlib import Path

    exe = command.split()[0]
    return bool(shutil.which(exe) or Path(exe).exists())


def env_float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, "") or default)
    except (TypeError, ValueError):
        return default
