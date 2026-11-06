"""Data models for the harmonica tab engine."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Note:
    midi: int
    start: float
    duration: float
    voice_index: int = 0
    measure: int = 0
    is_melody: bool = False
    ornament: str = "none"


@dataclass
class Voice:
    name: str
    notes: list[Note] = field(default_factory=list)


@dataclass
class Score:
    title: str = ""
    fifths: int = 0
    mode: str = "major"
    meter: str = "4/4"
    voices: list[Voice] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass
class BendPoint:
    note_midi: int
    tab: str
    technique: str
    measure: int


@dataclass
class SubstitutionPoint:
    original_midi: int
    replaced_midi: int
    reason: str
    measure: int


@dataclass
class DecompositionPoint:
    action: str
    measure: int
    detail: str = ""


class EngineError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(f"[{code}] {message}")
        self.code = code


ERR_NO_VOICES = "ERR_NO_VOICES"
ERR_FORMAT = "ERR_FORMAT"
