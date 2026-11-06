"""Reachability tables for the three target backends.

Data sources (verified against primary sources, see spec sections 6-8):
- chromatic: Hohner 12-hole C solo layout (blow/draw + slide)
- diatonic: Richter 10-hole layout + bend tables L1 (Lee Oskar official) / L2 (extended) / L3 (overblow)
- tremolo: double-reed layout (blow = tonic triad, draw = remaining degrees)
"""
from __future__ import annotations

C4 = 60
C7 = 96
RANGE_MIN = C4
RANGE_MAX = C7
HARD_MIN = 12
HARD_MAX = 108

_PC = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

PC_TO_FIFTHS = {0: 0, 1: -5, 2: 2, 3: -3, 4: 4, 5: -1, 6: 6, 7: 1, 8: -4, 9: 3, 10: -2, 11: 5}
FIFTHS_TO_PC = {v: k for k, v in PC_TO_FIFTHS.items()}
KEY_NAMES = {-7: "Cb", -6: "Gb", -5: "Db", -4: "Ab", -3: "Eb", -2: "Bb", -1: "F",
             0: "C", 1: "G", 2: "D", 3: "A", 4: "E", 5: "B", 6: "F#", 7: "C#"}

# Single movable-do spelling table shared by 数字谱 producers (`engine.numbertab`,
# `engine.jianpu.ir`): rel pitch class (midi - tonic) % 12 -> degree text.
# Flat spellings for the lowered degrees of flat keys, '#' for the raised 4.
DEGREE_ACC = {
    0: "1", 1: "b2", 2: "2", 3: "b3", 4: "3", 5: "4",
    6: "#4", 7: "5", 8: "b6", 9: "6", 10: "b7", 11: "7",
}


def pc_name(midi: int) -> str:
    return _PC[midi % 12]


def note_name(midi: int) -> str:
    return f"{_PC[midi % 12]}{midi // 12 - 1}"


# ---------------------------------------------------------------- chromatic
_BLOW = [60, 64, 67, 72, 76, 79, 84, 88, 91, 96, 100, 103]
_DRAW = [62, 65, 69, 71, 74, 77, 81, 83, 86, 89, 93, 95]


def _chromatic_positions() -> dict[int, str]:
    cands: dict[int, list[tuple[bool, int, str]]] = {}
    for i, pitch in enumerate(_BLOW):
        hole = i + 1
        for slide in (False, True):
            cands.setdefault(pitch + (1 if slide else 0), []).append((slide, hole, "B"))
    for i, pitch in enumerate(_DRAW):
        hole = i + 1
        for slide in (False, True):
            cands.setdefault(pitch + (1 if slide else 0), []).append((slide, hole, "D"))
    out = {}
    for p, cs in cands.items():
        cs.sort(key=lambda c: (c[0], c[1], c[2] == "D"))
        slide, hole, breath = cs[0]
        out[p] = f"{hole}{breath}{'s' if slide else ''}"
    return out


CHROMATIC_POSITIONS = _chromatic_positions()
CHROMATIC_EXTENDED = {p for p in CHROMATIC_POSITIONS if p > C7}

# ---------------------------------------------------------------- diatonic
_DIA_BLOW = [60, 64, 67, 72, 76, 79, 84, 88, 91, 96]
_DIA_DRAW = [62, 67, 71, 74, 77, 81, 83, 86, 89, 93]

DIATONIC_BLOW_NOTES = _DIA_BLOW
DIATONIC_DRAW_NOTES = _DIA_DRAW

_L1_BENDS = [(1, "d", 1), (2, "d", 1), (2, "d", 2), (3, "d", 1), (3, "d", 2),
             (3, "d", 3), (4, "d", 1), (6, "d", 1), (8, "b", 1), (9, "b", 1), (10, "b", 1)]
_L2_EXTRA = [(7, "d", 1), (8, "d", 1), (10, "d", 1), (7, "b", 1)]
_L3_EXTRA = {75: "OB4", 78: "OB5"}  # D#5, F#5


def _base_tabs() -> dict[int, str]:
    t = {}
    for i, p in enumerate(_DIA_BLOW):
        t[p] = f"{i + 1}b"
    for i, p in enumerate(_DIA_DRAW):
        t[p] = f"{i + 1}d"
    return t


def _level_tabs(bends) -> dict[int, str]:
    t = _base_tabs()
    for hole, breath, n in bends:
        base = _DIA_BLOW[hole - 1] if breath == "b" else _DIA_DRAW[hole - 1]
        t.setdefault(base - n, f"{hole}{breath}-{n}")
    return t


DIATONIC_L1 = _level_tabs(_L1_BENDS)
DIATONIC_L2 = _level_tabs(_L1_BENDS + _L2_EXTRA)
DIATONIC_L3 = {**DIATONIC_L2, **_L3_EXTRA}

DIATONIC_MATRIX: dict[int, dict[str, str | None]] = {}
for _p in range(RANGE_MIN, RANGE_MAX + 1):
    DIATONIC_MATRIX[_p] = {
        "L1": DIATONIC_L1.get(_p),
        "L2": DIATONIC_L2.get(_p),
        "L3": DIATONIC_L3.get(_p),
    }

def is_bend_tab(tab: str) -> bool:
    return "-" in tab or tab.startswith("OB")


def diatonic_cost(midi: int, harp_root_midi: int, bend_level: str = "L2") -> tuple[str, str | None]:
    rel = midi - harp_root_midi + C4
    if rel < 48 or rel > 107:
        return "missing", None
    from .lookup import lookup
    tab = lookup(rel, "diatonic", bend_level=bend_level)
    if tab is None:
        return "missing", None
    if is_bend_tab(tab):
        return "bend", tab
    return "ok", tab


# ---------------------------------------------------------------- tremolo
_BLOW_PAT = [0, 4, 7]
_DRAW_PAT = [2, 5, 9, 11]
_HOLES = 24


def tremolo_positions(key_root_midi: int) -> dict[int, str]:
    pos: dict[int, str] = {}
    for h in range(1, _HOLES + 1):
        octv = (h - 1) // 3
        blow_p = key_root_midi + 12 * octv + _BLOW_PAT[(h - 1) % 3]
        if RANGE_MIN <= blow_p <= RANGE_MAX:
            pos.setdefault(blow_p, f"{h}B")
        j = (h - 1) % 4
        if j == 3:
            draw_p = key_root_midi + 11 + 12 * ((h - 1) // 4)
        else:
            draw_p = key_root_midi + 12 * ((h - 1) // 4) + _DRAW_PAT[j]
        if RANGE_MIN <= draw_p <= RANGE_MAX:
            pos.setdefault(draw_p, f"{h}D")
    return pos
