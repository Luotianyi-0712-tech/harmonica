"""Score parsers (MusicXML / MIDI / ABC) and format dispatch."""
from __future__ import annotations

from ..model import EngineError, Score, ERR_FORMAT
from . import musicxml, midi, abc


def parse_input(data: bytes, fmt: str) -> Score:
    if fmt == "musicxml":
        return musicxml.parse(data)
    if fmt == "midi":
        return midi.parse(data)
    if fmt == "abc":
        return abc.parse(data)
    raise EngineError(ERR_FORMAT, f"unknown input format: {fmt}")
