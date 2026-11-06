"""Ten-hole backend: level-1 octave shift pass + level-3/4 resolution pass.

The four-level missing-note chain (spec 5.5) is split across two passes:
- pass 1 (`convert`): direct lookup + level 1 (octave shift); remaining notes
  are returned unresolved.
- pass 2 (`finish`): runs only after level-2 suggestions have been offered;
  applies level 3 (substitution) then level 4 (hard warning).
"""
from __future__ import annotations

from .lookup import lookup, which_level
from .model import BendPoint, DecompositionPoint, Note, SubstitutionPoint
from .tables import C4, C7, is_bend_tab, note_name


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


def convert(melody: list[Note], opts, harp_root_midi: int = C4):
    """Pass 1: direct lookup + level-1 octave shift.

    Returns (final, tabs, bends, decomps, warnings, unresolved) where
    unresolved is a list of (melody_index, note, rel_midi).
    """
    final: list[Note] = []
    tabs: list[str | None] = []
    bends: list[BendPoint] = []
    decomps: list[DecompositionPoint] = []
    warnings: list[str] = []
    unresolved: list[tuple[int, Note, int]] = []
    for i, n in enumerate(melody):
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
        unresolved.append((i, n, m))
    return final, tabs, bends, decomps, warnings, unresolved


def _find_substitute(rel_midi: int, opts) -> int | None:
    for d in (1, 2):
        for sign in (1, -1):
            cand = rel_midi + sign * d
            if C4 <= cand <= C7 and lookup(cand, "diatonic", opts.bend_level, opts.overblow):
                return cand
    return None


def finish(melody: list[Note], unresolved: list[tuple[int, Note, int]], opts,
           harp_root_midi: int, final, tabs, bends, subs, decomps, warnings) -> None:
    """Pass 2: level-3 substitution (passing-tone aware) then level-4 hard warning."""
    for i, n, m in unresolved:
        sub = None
        if n.duration <= 0.5:
            prev_note = melody[i - 1] if i > 0 else None
            next_note = melody[i + 1] if i + 1 < len(melody) else None
            for cand in (prev_note, next_note):
                if cand is None:
                    continue
                rel_cand = cand.midi - harp_root_midi + C4
                if C4 <= rel_cand <= C7 and lookup(rel_cand, "diatonic",
                                                   opts.bend_level, opts.overblow):
                    sub = rel_cand
                    break
        if sub is None:
            sub = _find_substitute(m, opts)
        if sub is not None:
            out_midi = n.midi + (sub - m)
            subs.append(SubstitutionPoint(
                original_midi=n.midi, replaced_midi=out_midi,
                reason="strong" if n.duration > 0.5 else "passing_tone",
                measure=n.measure))
            _emit(n, out_midi, lookup(sub, "diatonic", opts.bend_level, opts.overblow),
                  final, tabs, bends, opts, sub)
            continue
        warnings.append(f"音 {note_name(n.midi)} 在十孔上无法演奏（硬告警）")
        final.append(Note(midi=n.midi + (m - (n.midi - harp_root_midi + C4)),
                          start=n.start, duration=n.duration, measure=n.measure))
        tabs.append(None)
