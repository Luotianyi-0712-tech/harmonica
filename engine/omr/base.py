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
    """Outcome of one recognition run."""

    musicxml: bytes
    engine: str
    source: str = ""                 # input filename
    warnings: list[str] = field(default_factory=list)
    engine_version: str = ""

    @property
    def ok(self) -> bool:
        return bool(self.musicxml)


class OMREngine(ABC):
    """One recogniser. Subclasses wrap a concrete tool."""

    name: str = "base"
    # preferred media: "image", "pdf", or "any"
    media: str = "any"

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
