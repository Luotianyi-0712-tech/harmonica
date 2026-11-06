"""Key detection (Krumhansl-Schmuckler pitch-class profiles).

Pure Python, no music21. Used for MIDI/audio/OMR inputs that carry no explicit
key signature. For minor keys the returned ``fifths`` is the **relative major**
key signature (MusicXML convention: A minor -> fifths=0), while ``tonic_pc`` is
the actual minor tonic (A=9).
"""
from __future__ import annotations

from dataclasses import dataclass

from .model import Note, Score
from .tables import FIFTHS_TO_PC, PC_TO_FIFTHS

# Krumhansl & Kessler (1982) probe-tone profiles.
MAJOR_PROFILE = [6.35, 2.23, 3.48, 2.33, 4.38, 4.09,
                 2.52, 5.19, 2.39, 3.66, 2.29, 2.88]
MINOR_PROFILE = [6.33, 2.68, 3.52, 5.38, 2.60, 3.53,
                 2.54, 4.75, 3.98, 2.69, 3.34, 3.17]

_PC_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


@dataclass
class KeyGuess:
    fifths: int
    mode: str
    tonic_pc: int
    confidence: float

    @property
    def label(self) -> str:
        name = _PC_NAMES[self.tonic_pc % 12]
        return f"{name} {'minor' if self.mode == 'minor' else 'major'}"


def _histogram(notes: list[Note]) -> list[float]:
    hist = [0.0] * 12
    for n in notes:
        if n.is_rest:
            continue
        dur = n.duration if n.duration and n.duration > 0 else 1.0
        hist[n.midi % 12] += dur
    total = sum(hist)
    return [x / total for x in hist] if total else [1 / 12] * 12


def _corr(a: list[float], b: list[float]) -> float:
    n = len(a)
    ma, mb = sum(a) / n, sum(b) / n
    num = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    da = sum((x - ma) ** 2 for x in a) ** 0.5
    db = sum((y - mb) ** 2 for y in b) ** 0.5
    if da == 0 or db == 0:
        return 0.0
    return num / (da * db)


def _rotated(profile: list[float], tonic: int) -> list[float]:
    # profile[0] is the tonic; align it to pitch class ``tonic``.
    return [profile[(pc - tonic) % 12] for pc in range(12)]


def detect_key(notes: list[Note], *, default_fifths: int = 0,
               default_mode: str = "major") -> KeyGuess:
    """Detect the most likely major/minor key for a note stream."""
    pitched = [n for n in notes if not n.is_rest]
    if not pitched:
        tonic = FIFTHS_TO_PC[default_fifths]
        return KeyGuess(default_fifths, default_mode, tonic, 0.0)
    hist = _histogram(pitched)
    best: tuple[float, int, str] | None = None
    for tonic in range(12):
        for mode, profile in (("major", MAJOR_PROFILE), ("minor", MINOR_PROFILE)):
            corr = _corr(hist, _rotated(profile, tonic))
            if best is None or corr > best[0]:
                best = (corr, tonic, mode)
    assert best is not None
    corr, tonic, mode = best
    fifths = PC_TO_FIFTHS[(tonic + 3) % 12] if mode == "minor" else PC_TO_FIFTHS[tonic]
    confidence = max(0.0, min(1.0, corr))
    return KeyGuess(fifths, mode, tonic, confidence)


def detect_score_key(score: Score) -> KeyGuess:
    return detect_key(score.all_notes(), default_fifths=score.fifths,
                      default_mode=score.mode)


def apply_detected_key(score: Score, *, min_confidence: float = 0.45) -> Score:
    """Detect and apply a key only when the score lacks an explicit signature."""
    if score.key_explicit:
        return score
    guess = detect_score_key(score)
    if guess.confidence >= min_confidence:
        score.fifths = guess.fifths
        score.mode = guess.mode
        score.key_explicit = True
    else:
        score.warnings.append(
            f"调性检测置信度低（{guess.confidence:.2f}），已使用默认 C 调；可在界面覆盖")
    return score


def jianpu_tonic_pc(fifths: int, mode: str) -> int:
    """Tonic used by jianpu.

    Major: the key tonic. Minor: the relative major tonic (国内惯例 1=关系大调,
    主音 6). The engine's ``transpose.tonic_pc`` intentionally keeps the actual
    minor tonic for transposition/position logic, so jianpu must use this helper.
    """
    if mode == "minor":
        return FIFTHS_TO_PC[fifths]
    return FIFTHS_TO_PC[fifths]
