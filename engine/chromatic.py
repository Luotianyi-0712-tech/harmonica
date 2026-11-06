"""Chromatic backend: range adaptation + position lookup (always reachable)."""
from __future__ import annotations

from .model import DecompositionPoint, Note
from .tables import CHROMATIC_POSITIONS, C4, C7, note_name


def convert(melody: list[Note]) -> tuple[list[Note], list[str], list[DecompositionPoint]]:
    final: list[Note] = []
    tabs: list[str] = []
    decomps: list[DecompositionPoint] = []
    for n in melody:
        m = n.midi
        orig = m
        while m not in CHROMATIC_POSITIONS:
            m += 12 if m < C4 else -12
        if m != orig:
            decomps.append(DecompositionPoint(
                "octave_shift", n.measure, f"{note_name(orig)} -> {note_name(m)}"))
        final.append(Note(midi=m, start=n.start, duration=n.duration, measure=n.measure))
        tabs.append(CHROMATIC_POSITIONS[m])
    return final, tabs, decomps
