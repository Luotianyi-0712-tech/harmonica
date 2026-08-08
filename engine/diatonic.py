"""Ten-hole backend: bend lookup + four-level missing-note decision chain.

All lookups happen in the relative frame (C-frame of the harp in use); for a
keyed harp the relative frame is transposed so fingering patterns carry over.
"""
from __future__ import annotations

from .lookup import is_bend_tab, lookup, which_level
from .model import BendPoint, DecompositionPoint, Note, SubstitutionPoint
from .tables import C4, C7, note_name


def _shift_to_range(m: int) -> int:
    while not (C4 <= m <= C7):
        m += 12 if m < C4 else -12
    return m


def _emit(note: Note, out_midi: int, tab: str, final, tabs, bends, opts, rel_midi: int) -> None:
    final.append(Note(midi=out_midi, start=note.start, duration=note.duration,
                      measure=note.measure))
    tabs.append(tab)
    lv = which_level(rel_midi, overblow=opts.overblow)
    if lv and is_bend_tab(tab):
        bends.append(BendPoint(note_midi=out_midi, tab=tab, technique=lv, measure=note.measure))


def _find_substitute(m: int, opts) -> int | None:
    for d in (1, 2):
        for sign in (1, -1):
            cand = m + sign * d
            if C4 <= cand <= C7 and lookup(cand, "diatonic", opts.bend_level, opts.overblow):
                return cand
    return None


def convert(melody: list[Note], opts, harp_root_midi: int = C4):
    """Returns (final_notes, tabs, bends, substitutions, decompositions, warnings)."""
    final: list[Note] = []
    tabs: list[str | None] = []
    bends: list[BendPoint] = []
    subs: list[SubstitutionPoint] = []
    decomps: list[DecompositionPoint] = []
    warnings: list[str] = []
    for n in melody:
        orig = n.midi
        rel = n.midi - harp_root_midi + C4
        m = _shift_to_range(rel)
        if m != rel:
            shift = m - rel
            decomps.append(DecompositionPoint(
                "octave_shift", n.measure,
                f"{note_name(orig)} -> {note_name(orig + shift)}"))
        tab = lookup(m, "diatonic", opts.bend_level, opts.overblow)
        if tab:
            _emit(n, orig + (m - rel), tab, final, tabs, bends, opts, m)
            continue
        done = False
        for oct_shift in (12, -12, 24, -24):
            cand = m + oct_shift
            if not (C4 <= cand <= C7):
                continue
            cand_tab = lookup(cand, "diatonic", opts.bend_level, opts.overblow)
            if cand_tab:
                out_midi = orig + (cand - rel)
                decomps.append(DecompositionPoint(
                    "octave_shift", n.measure,
                    f"{note_name(orig)} -> {note_name(out_midi)}"))
                _emit(n, out_midi, cand_tab, final, tabs, bends, opts, cand)
                done = True
                break
        if done:
            continue
        sub = _find_substitute(m, opts)
        if sub is not None:
            out_midi = orig + (sub - rel)
            subs.append(SubstitutionPoint(
                original_midi=orig, replaced_midi=out_midi,
                reason="strong" if n.duration > 0.5 else "passing_tone",
                measure=n.measure))
            _emit(n, out_midi, lookup(sub, "diatonic", opts.bend_level, opts.overblow),
                  final, tabs, bends, opts, sub)
            continue
        warnings.append(f"音 {note_name(orig)} 在十孔上无法演奏（硬告警）")
        final.append(Note(midi=orig + (m - rel), start=n.start, duration=n.duration,
                          measure=n.measure))
        tabs.append(None)
    return final, tabs, bends, subs, decomps, warnings
