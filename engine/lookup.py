"""Public lookup seam: pitch x backend x technique level -> tab or None."""
from __future__ import annotations

from .model import EngineError, ERR_FORMAT
from .tables import (
    CHROMATIC_POSITIONS,
    DIATONIC_MATRIX,
    C4,
    C7,
    tremolo_positions,
)


def lookup(midi: int, backend: str, bend_level: str = "L2",
           overblow: bool = False, harp_key_midi: int = C4) -> str | None:
    if backend == "chromatic":
        return CHROMATIC_POSITIONS.get(midi)
    if backend == "diatonic":
        if not (C4 <= midi <= C7):
            return None
        row = DIATONIC_MATRIX[midi]
        level = "L2" if bend_level == "L2" else "L1"
        if row[level]:
            return row[level]
        if overblow and row["L3"]:
            return row["L3"]
        return None
    if backend == "tremolo":
        return tremolo_positions(harp_key_midi).get(midi)
    raise EngineError(ERR_FORMAT, f"unknown backend: {backend}")


def which_level(midi: int, overblow: bool = False) -> str | None:
    """Minimum technique level required to play this pitch on a ten-hole."""
    if not (C4 <= midi <= C7):
        return None
    row = DIATONIC_MATRIX[midi]
    if row["L1"]:
        return "L1"
    if row["L2"]:
        return "L2"
    if overblow and row["L3"]:
        return "L3"
    return None


def is_bend_tab(tab: str) -> bool:
    return "-" in tab or tab.startswith("OB")
