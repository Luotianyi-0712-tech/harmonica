"""Transposition and key-adaptation engine."""
from __future__ import annotations

from .model import EngineError, ERR_FORMAT
from .tables import KEY_NAMES, PC_TO_FIFTHS, FIFTHS_TO_PC, _PC, diatonic_cost


def key_to_pc(name: str) -> int:
    """Key name (``C``, ``Bb``, ``F#``) -> pitch class 0..11.

    The old v1 implementation returned the *fifths* value here; that happened
    to work for D (fifths=2 == pc 2) but was wrong for G/F/A. The library UI and
    ``apply_key_adaptation`` both need a real pitch class.
    """
    fifths = {v: k for k, v in KEY_NAMES.items()}.get(name)
    if fifths is None:
        raise EngineError(ERR_FORMAT, f"unknown key name: {name}")
    return FIFTHS_TO_PC[fifths]


def transposed_key(fifths: int, semitones: int) -> int:
    pc = FIFTHS_TO_PC[fifths]
    return PC_TO_FIFTHS[(pc + semitones) % 12]


def key_label(fifths: int, mode: str = "major") -> str:
    if mode == "minor":
        # ``fifths`` is the key signature (relative major); the actual minor
        # tonic is a minor third below it (A minor -> fifths 0 -> "Am", not Cm).
        name = _PC[(FIFTHS_TO_PC[fifths] - 3) % 12] + "m"
    else:
        name = KEY_NAMES[fifths]
    n = abs(fifths)
    acc = "无升降号" if n == 0 else f"{n}{'#' if fifths > 0 else 'b'}"
    return f"{name}（{acc}）"


def tonic_pc(fifths: int, mode: str) -> int:
    pc = FIFTHS_TO_PC[fifths]
    if mode == "minor":
        pc = (pc - 3) % 12
    return pc


def suggest_key_adaptation(melody: list[Note], bend_level: str = "L2",
                           overblow: bool = False,
                           tune_fifths: int = 0, tune_mode: str = "major") -> list[str]:
    """Rank harp-key x position candidates. Candidates with zero missing notes
    rank first (by bend count); others rank by (missing, bends) afterwards."""
    t = tonic_pc(tune_fifths, tune_mode)
    candidates = []
    seen: set[int] = set()
    for root_pc, position, note in (
        (t, "第 1 把位", "琴键即调"),
        ((t + 7) % 12, "第 2 把位", "上纯五度琴"),
        (0, "第 1 把位", "C 琴"),
    ):
        if root_pc in seen:
            continue
        seen.add(root_pc)
        bends = missing = 0
        for n in melody:
            kind, _ = diatonic_cost(n.midi, root_pc + 60, bend_level)
            if kind == "bend":
                bends += 1
            elif kind == "missing":
                missing += 1
        candidates.append((missing, bends, root_pc, position, note))
    zero_missing = [c for c in candidates if c[0] == 0]
    others = [c for c in candidates if c[0] > 0]
    ordered = sorted(zero_missing, key=lambda c: (c[1], c[0])) + \
        sorted(others, key=lambda c: (c[0], c[1]))
    out = []
    for missing, bends, root_pc, position, note in ordered:
        out.append(f"{_PC[root_pc]} 调琴 {position}（{note}）：弯音 {bends} 处，缺音 {missing}")
    return out
