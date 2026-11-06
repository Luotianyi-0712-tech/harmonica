"""OMR engine abstraction: recognise a score image/PDF into MusicXML.

This package wraps several interchangeable optical-music-recognition engines
(homr, oemer, Audiveris) behind one interface so the web layer can offer them all
and fall back gracefully. Every engine produces MusicXML (the staff-notation
source of truth); downstream jianpu/tab conversion is fully deterministic and
engine-independent.

Real engines invoke heavyweight external tools that may not be installed on a
given deployment. Each adapter therefore exposes ``available()`` and raises
:class:`OMREngineUnavailable` when its tool is missing, letting the registry walk
a fallback chain instead of failing hard.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field


class OMRError(Exception):
    """Base class for OMR failures."""
    code = "ERR_OMR"


class OMREngineUnavailable(OMRError):
    """The engine's backing tool is not installed / not runnable."""
    code = "ERR_OMR_UNAVAILABLE"


class OMRRecognitionError(OMRError):
    """The engine ran but could not recognise the input."""
    code = "ERR_OMR_RECOGNITION"


@dataclass
class OMRResult:
    """Outcome of one recognition run.

    Staff engines fill ``musicxml``; 数字谱 engines fill ``text`` (our number-tab
    grammar, parsed by :mod:`engine.jianputext`).
    """

    musicxml: bytes
    engine: str
    source: str = ""                 # input filename
    warnings: list[str] = field(default_factory=list)
    engine_version: str = ""
    text: str = ""                   # 数字谱 text (jianpu engines only)
    notation: str = "staff"          # "staff" | "jianpu"

    @property
    def ok(self) -> bool:
        return bool(self.musicxml or self.text)


class OMREngine(ABC):
    """One recogniser. Subclasses wrap a concrete tool."""

    name: str = "base"
    # preferred media: "image", "pdf", or "any"
    media: str = "any"
    # notation family this engine recognises: "staff" or "jianpu"
    notation: str = "staff"

    @abstractmethod
    def available(self) -> bool:
        """True when the backing tool can run in this environment."""

    @abstractmethod
    def recognize(self, data: bytes, *, filename: str = "",
                  hint: str = "") -> OMRResult:
        """Turn score image/PDF bytes into MusicXML.

        Raises :class:`OMREngineUnavailable` when the tool is missing and
        :class:`OMRRecognitionError` when recognition itself fails.
        """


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
