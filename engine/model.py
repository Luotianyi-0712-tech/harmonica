"""Data models for the harmonica tab engine (v2).

The v1 fields are kept with defaults so every existing parser/consumer keeps
working. v2 adds stable ids, ties, rests, confidence, tempo, pickup and a
measure table; ``engine.score.normalize`` fills the new fields.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Note:
    midi: int
    start: float                 # quarter-note units
    duration: float              # quarter-note units
    voice_index: int = 0
    measure: int = 0
    is_melody: bool = False
    ornament: str = "none"
    # v2 fields (defaults keep v1 call sites valid)
    id: str = ""
    tie_to_next: bool = False
    tie_from_prev: bool = False
    is_rest: bool = False
    confidence: float = 1.0
    source_span: tuple[int, int] | None = None
    tuplet: tuple[int, int] | None = None   # (actual, normal), e.g. (3, 2)
    # v3: MIDI note-on velocity (0-127). Defaults keep every v2 constructor
    # valid; parsers that have no dynamics leave it neutral.
    velocity: int = 80


@dataclass
class Voice:
    name: str
    notes: list[Note] = field(default_factory=list)
    # v3: instrument identity from the source file. All three default to
    # "unknown" so ``Voice(name, notes)`` call sites (MusicXML, ABC, text, OMR,
    # audio) keep working unchanged; only the MIDI parser fills them today.
    program: int | None = None
    channel: int | None = None
    is_drum: bool = False


@dataclass
class Measure:
    """One bar in the normalized score.

    ``start`` and ``beats`` are quarter-note units. ``beats`` is the actual
    length of the bar (pickup bars are shorter than the meter).
    """

    number: int
    start: float
    beats: float
    pickup: bool = False
    barline: str = "single"      # single|double|end|repeat_start|repeat_end
    ending: int = 0

    @property
    def end(self) -> float:
        return self.start + self.beats


@dataclass
class Score:
    title: str = ""
    fifths: int = 0
    mode: str = "major"
    meter: str = "4/4"
    voices: list[Voice] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    # v2 fields
    composer: str = ""
    tempo: int = 90
    pickup_beats: float = 0.0
    measures: list[Measure] = field(default_factory=list)
    rests: list[Note] = field(default_factory=list)
    source: dict = field(default_factory=dict)
    key_explicit: bool = False   # True when the input carried a key signature
    time_explicit: bool = False  # True when the input carried a time signature

    def all_notes(self) -> list[Note]:
        """Pitched notes from every voice (rests excluded)."""
        return [n for v in self.voices for n in v.notes if not n.is_rest]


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
