"""Tremolo backend: keyed-scale check + substitution (no bends, no slide)."""
from __future__ import annotations

from .model import DecompositionPoint, Note, SubstitutionPoint
from .tables import C4, C7, KEY_NAMES, note_name, tremolo_positions
from .transpose import tonic_pc


def convert(melody: list[Note], opts, key_fifths: int, mode: str):
    """Returns (final_notes, tabs, substitutions, decompositions, warnings)."""
    if opts.harp_key_midi is not None:
        root = opts.harp_key_midi
    else:
        root = 60 + tonic_pc(key_fifths, mode)
    pos = tremolo_positions(root)
    final: list[Note] = []
    tabs: list[str | None] = []
    subs: list[SubstitutionPoint] = []
    decomps: list[DecompositionPoint] = []
    warnings: list[str] = []
    for n in melody:
        m = n.midi
        if m in pos:
            final.append(Note(midi=m, start=n.start, duration=n.duration, measure=n.measure))
            tabs.append(pos[m])
            continue
        cand = None
        for oct_shift in (12, -12, 24, -24):
            c = m + oct_shift
            if C4 <= c <= C7 and c in pos:
                cand = c
                break
        if cand is not None:
            decomps.append(DecompositionPoint(
                "octave_shift", n.measure, f"{note_name(m)} -> {note_name(cand)}"))
            final.append(Note(midi=cand, start=n.start, duration=n.duration, measure=n.measure))
            tabs.append(pos[cand])
            continue
        sub = None
        for d in (1, 2):
            for sign in (1, -1):
                c = m + sign * d
                if c in pos:
                    sub = c
                    break
            if sub is not None:
                break
        if sub is not None:
            subs.append(SubstitutionPoint(
                original_midi=m, replaced_midi=sub,
                reason="strong" if n.duration > 0.5 else "passing_tone",
                measure=n.measure))
            final.append(Note(midi=sub, start=n.start, duration=n.duration, measure=n.measure))
            tabs.append(pos[sub])
            continue
        warnings.append(f"音 {note_name(m)} 在复音琴上无法演奏（硬告警）")
        final.append(Note(midi=m, start=n.start, duration=n.duration, measure=n.measure))
        tabs.append(None)
    return final, tabs, subs, decomps, warnings
