"""Number-tab notation (数字谱) generation: degree numbers + octave marks + ties.

Convention (user-confirmed): degree 1 = tonic at octave 5 (C5 for C major);
one octave below is wrapped in (), one above in 【】; sharp = '#' prefix;
each full beat beyond the first adds one '～' tie mark.
"""
from __future__ import annotations

from .model import Note

_DEGREE = {0: "1", 2: "2", 4: "3", 5: "4", 7: "5", 9: "6", 11: "7"}
_SHARP = {1: "#1", 3: "#2", 6: "#4", 8: "#5", 10: "#6"}

BASE_OCTAVE = 5  # degree 1 sits at octave 5 (midi 72..83 zone)


def number_tokens(melody: list[Note], tonic_pc: int) -> list[str]:
    """Convert a note stream to number-tab tokens (one per note).

    tonic_pc: pitch class of the piece's tonic (0=C ... 11=B), from the
    transposed key signature.
    """
    out = []
    for n in melody:
        rel = (n.midi - tonic_pc) % 12
        degree = _DEGREE.get(rel, _SHARP.get(rel))
        if degree is None:
            out.append("?")
            continue
        oct_layer = (n.midi // 12) - (BASE_OCTAVE + 1)
        ties = max(0, round(n.duration - 1))
        token = degree
        if oct_layer > 0:
            token = "【" * oct_layer + token + "】" * oct_layer
        elif oct_layer < 0:
            token = "(" * (-oct_layer) + token + ")" * (-oct_layer)
        out.append(token + "～" * ties)
    return out
