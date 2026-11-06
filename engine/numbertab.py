"""Number-tab notation (数字谱) generation: degree numbers + octave marks + durations.

Conventions (user-confirmed; duration marks added 2026-10-13):
- degree 1 = tonic at octave 5 (C5 for C major);
- one octave below is wrapped in (), one above in 【】;
- accidentals use the shared movable-do spelling `engine.tables.DEGREE_ACC`
  (b2/b3/#4/b6/b7), the same table the jianpu IR uses, so text and rendering
  agree for the same pitch;
- durations: one '～' per extra whole beat beyond the first (existing rule),
  '_' halves the value below a beat (八分音符 = '_', 十六分音符 = '__'),
  '·' is an augmentation dot. Examples: 2 beats -> '5～', 3 -> '5～～',
  0.5 -> '5_', 0.25 -> '5__', 1.5 -> '5·', 0.75 -> '5_·', 2.5 -> '5～～_'.

`value = base + ties` with base = (1/2^underlines) * (2 - 2^-dots) and
ties = the number of '～' — the same rule is used by `engine.jianputext` when
parsing a 数字谱 text back into notes, so generated tokens round-trip.
"""
from __future__ import annotations

import math

from .model import Note
from .tables import DEGREE_ACC

BASE_OCTAVE = 5  # degree 1 sits at octave 5 (midi 72..83 zone)


def duration_suffix(beats: float) -> str:
    """Duration marks appended to a number token (see module docstring)."""
    ties, underlines, dots = duration_marks(beats)
    return "～" * ties + "_" * underlines + "·" * dots


def duration_marks(beats: float) -> tuple[int, int, int]:
    """Map a duration in quarter-note units to (ties, underlines, dots)."""
    beats = max(0.0, float(beats))
    if beats <= 1e-9:
        return (0, 0, 0)
    # integer beats keep the established '～' convention (one per extra beat)
    if abs(beats - round(beats)) < 1e-6:
        whole = int(round(beats))
        return (max(0, whole - 1), 0, 0)
    # standard single values, dotted first (1.5 -> '·', 0.75 -> '_·')
    for base, dots in ((1.0, 1), (0.5, 1), (0.25, 1), (0.125, 1),
                       (0.5, 0), (0.25, 0), (0.125, 0)):
        if abs(beats - base * (1.5 if dots else 1.0)) < 1e-6:
            return (0, _base_underline(base), dots)
    # mixed values: whole beats + a standard remainder (2.5 -> '～～_')
    whole = int(beats)
    rest = beats - whole
    for base, dots in ((0.5, 1), (0.5, 0), (0.25, 1), (0.25, 0), (0.125, 0)):
        if abs(rest - base * (1.5 if dots else 1.0)) < 1e-6:
            return (whole, _base_underline(base), dots)
    # odd values (triplets etc.): nearest power-of-two underline count
    return (whole, max(1, min(int(round(-math.log2(rest))), 3)), 0)


def _base_underline(base: float) -> int:
    if base >= 1:
        return 0
    return max(1, min(int(round(-math.log2(base))), 3))


def number_tokens(melody: list[Note], tonic_pc: int) -> list[str]:
    """Convert a note stream to number-tab tokens (one per note).

    tonic_pc: pitch class of the piece's tonic (0=C ... 11=B), from the
    transposed key signature. Accidentals use the shared movable-do spelling
    (`engine.tables.DEGREE_ACC`: b2/b3/#4/b6/b7) so the text row and the jianpu
    rendering spell the same pitch the same way.
    """
    out = []
    for n in melody:
        rel = (n.midi - tonic_pc) % 12
        degree = DEGREE_ACC.get(rel, "?")
        oct_layer = (n.midi // 12) - (BASE_OCTAVE + 1)
        token = degree
        if oct_layer > 0:
            token = "【" * oct_layer + token + "】" * oct_layer
        elif oct_layer < 0:
            token = "(" * (-oct_layer) + token + ")" * (-oct_layer)
        out.append(token + duration_suffix(n.duration))
    return out
