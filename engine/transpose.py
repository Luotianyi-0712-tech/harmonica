"""Transposition and key-adaptation engine."""
from __future__ import annotations

from .model import Note
from .tables import KEY_NAMES, PC_TO_FIFTHS, FIFTHS_TO_PC, _PC, diatonic_cost

_KEY_TO_PC = {name: pc for pc, name in {
    0: "C", 1: "G", 2: "D", 3: "A", 4: "E", 5: "B", 6: "F#", 7: "C#",
    -1: "F", -2: "Bb", -3: "Eb", -4: "Ab", -5: "Db", -6: "Gb", -7: "Cb"}.items()}


def key_to_pc(name: str) -> int:
    return _KEY_TO_PC.get(name, 0)


def transposed_key(fifths: int, semitones: int) -> int:
    pc = FIFTHS_TO_PC[fifths]
    return PC_TO_FIFTHS[(pc + semitones) % 12]


def key_label(fifths: int, mode: str = "major") -> str:
    name = KEY_NAMES[fifths]
    if mode == "minor":
        name += "m"
    n = abs(fifths)
    acc = "无升降号" if n == 0 else f"{n}{'#' if fifths > 0 else 'b'}"
    return f"{name}（{acc}）"


def tonic_pc(fifths: int, mode: str) -> int:
    pc = FIFTHS_TO_PC[fifths]
    if mode == "minor":
        pc = (pc - 3) % 12
    return pc


def transpose_notes(notes: list[Note], semitones: int) -> list[Note]:
    for n in notes:
        n.midi += semitones
    return notes


def suggest_key_adaptation(melody: list[Note], bend_level: str = "L2",
                           overblow: bool = False,
                           tune_fifths: int = 0, tune_mode: str = "major") -> list[str]:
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
    candidates.sort(key=lambda c: (c[0], c[1]))
    out = []
    for missing, bends, root_pc, position, note in candidates:
        out.append(f"{_PC[root_pc]} 调琴 {position}（{note}）：弯音 {bends} 处，缺音 {missing}")
    return out
