"""Invariants I1-I4 and result verification (spec section 11.1)."""
from __future__ import annotations

from .lookup import lookup
from .tables import (CHROMATIC_POSITIONS, DIATONIC_L1, DIATONIC_L2, DIATONIC_L3,
                     C4, C7, is_bend_tab, tremolo_positions)

_KNOWN_DECOMP_ACTIONS = {
    "octave_shift", "chord_collapsed", "low_voice_dropped",
    "accompaniment_skipped", "ornament_dropped",
}


def invariant_i1(original: list[int], transposed: list[int], semitones: int) -> bool:
    return (len(original) == len(transposed)
            and all(t - o == semitones for o, t in zip(original, transposed)))


def invariant_i2(original_midi: int, final_midi: int) -> bool:
    """Octave shifts must keep the pitch class."""
    return original_midi % 12 == final_midi % 12


def invariant_i3() -> list[str]:
    """Reachability-matrix self-checks against the spec (7.3)."""
    violations: list[str] = []
    for m in range(C4, C7 + 1):
        if CHROMATIC_POSITIONS.get(m) is None:
            violations.append(f"chromatic position missing for {m}")
    if CHROMATIC_POSITIONS.get(97) != "10Bs":
        violations.append("chromatic extended C#7 wrong")
    l1_missing = {m for m in range(C4, C7 + 1) if DIATONIC_L1.get(m) is None}
    l2_missing = {m for m in range(C4, C7 + 1) if DIATONIC_L2.get(m) is None}
    l3_missing = {m for m in range(C4, C7 + 1) if DIATONIC_L3.get(m) is None}
    if l1_missing != {63, 75, 78, 82, 85, 92, 94}:
        violations.append(f"L1 missing set mismatch: {sorted(l1_missing)}")
    if l2_missing != {63, 75, 78, 94}:
        violations.append(f"L2 missing set mismatch: {sorted(l2_missing)}")
    if l3_missing != {63, 94}:
        violations.append(f"L3 missing set mismatch: {sorted(l3_missing)}")
    for m in range(C4, C7 + 1):
        if DIATONIC_L1.get(m) is not None and DIATONIC_L2.get(m) is None:
            violations.append(f"L2 not monotone at {m}")
    return violations


def _tab_to_pitch(level_map: dict[int, str]) -> dict[str, int]:
    return {tab: m for m, tab in level_map.items()}


def invariant_i4(result) -> list[str]:
    """Every bend/substitution in the output has a matching highlight record,
    and every tab round-trips to a pitch in the backend's table."""
    violations: list[str] = []
    bend_tabs = [t for t in result.tabs if t and is_bend_tab(t)]
    if len(bend_tabs) != len(result.bends):
        violations.append(
            f"bend tabs ({len(bend_tabs)}) != bend points ({len(result.bends)})")
    if result.backend == "diatonic":
        level = result.bend_level
        tab_map = _tab_to_pitch(DIATONIC_L2 if level == "L2" else DIATONIC_L1)
        for s in result.substitutions:
            if lookup(s.replaced_midi, "diatonic", bend_level=level,
                      overblow=result.overblow) is None:
                violations.append(f"substitution target {s.replaced_midi} unreachable")
        for t in result.tabs:
            if t is not None and t not in tab_map:
                violations.append(f"tab {t} not in diatonic table")
    elif result.backend == "tremolo":
        pos = tremolo_positions(result.harp_key_midi or 60)
        for s in result.substitutions:
            if s.replaced_midi not in pos:
                violations.append(f"substitution target {s.replaced_midi} unreachable")
        for t in result.tabs:
            if t is not None and t not in set(pos.values()):
                violations.append(f"tab {t} not in tremolo table")
    elif result.backend == "chromatic":
        for t in result.tabs:
            if t is not None and t not in set(CHROMATIC_POSITIONS.values()):
                violations.append(f"tab {t} not in chromatic table")
    for d in result.decompositions:
        if d.action not in _KNOWN_DECOMP_ACTIONS:
            violations.append(f"unknown decomposition action: {d.action}")
    return violations


def verify(result, original_midis: list[int] | None = None,
           transposed_midis: list[int] | None = None,
           semitones: int | None = None) -> list[str]:
    violations: list[str] = []
    if original_midis is not None and transposed_midis is not None and semitones is not None:
        if not invariant_i1(original_midis, transposed_midis, semitones):
            violations.append("I1 transposition invariant violated")
    if original_midis is not None and semitones is None:
        for orig, final in zip(original_midis, [n.midi for n in result.melody]):
            if orig != final and (final - orig) % 12 != 0:
                violations.append(f"I2 octave-shift invariant violated for {orig} -> {final}")
    violations += invariant_i3()
    violations += invariant_i4(result)
    return violations
