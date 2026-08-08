"""Tab text and note-name parser (feature 1 input).

Parses harmonica tab text (standard notation plus common aliases) and
note-name text into a note stream. Format version parameter reserved for the
standard format the user will define later.
"""
from __future__ import annotations

import re

from .model import EngineError, Note, Voice, ERR_FORMAT
from .tables import (CHROMATIC_POSITIONS, DIATONIC_BLOW_NOTES, DIATONIC_DRAW_NOTES,
                     DIATONIC_L2, DIATONIC_L3, _PC)

_TENHOLE_TAB_TO_MIDI: dict[str, int] = {}
for _i, _p in enumerate(DIATONIC_BLOW_NOTES):
    _TENHOLE_TAB_TO_MIDI.setdefault(f"{_i + 1}b", _p)
for _i, _p in enumerate(DIATONIC_DRAW_NOTES):
    _TENHOLE_TAB_TO_MIDI.setdefault(f"{_i + 1}d", _p)
for _m, _t in {**DIATONIC_L2, **DIATONIC_L3}.items():
    _TENHOLE_TAB_TO_MIDI.setdefault(_t, _m)

_CHROM_TAB_TO_MIDI: dict[str, int] = {t: m for m, t in CHROMATIC_POSITIONS.items()}

_RE_TEN = re.compile(r"^(\d{1,2})([bd])(?:-(\d))?$")
_RE_TEN_OB = re.compile(r"^OB(\d{1,2})$")
_RE_ALIAS_DASH = re.compile(r"^-(\d{1,2})([bd]?)$")
_RE_ALIAS_QUOTE = re.compile(r"^(\d{1,2})('{1,3})$")
_RE_CHROM = re.compile(r"^(\d{1,2})([BD])(s?)$")
_RE_NOTE = re.compile(r"^([A-Ga-g][#b]?)(\d{1})$")

_NOTE_PC = {"C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4,
            "F": 5, "F#": 6, "Gb": 6, "G": 7, "G#": 8, "Ab": 8, "A": 9,
            "A#": 10, "Bb": 10, "B": 11}

FORMATS = ("auto", "ten-hole", "chromatic", "note-names")


def _tokens(text: str) -> list[str]:
    return [t for t in re.split(r"[\s|]+", text.strip()) if t]


def _to_note_name_midi(token: str) -> int | None:
    m = _RE_NOTE.match(token)
    if not m:
        return None
    letter, octv = m.groups()
    pc = _NOTE_PC.get(letter.capitalize() if len(letter) == 1 else letter)
    if pc is None:
        return None
    return 12 * (int(octv) + 1) + pc


def _canonical_ten_hole(token: str) -> str | None:
    m = _RE_TEN.match(token)
    if m:
        hole, breath, bend = m.groups()
        return f"{hole}{breath}{'-' + bend if bend else ''}"
    m = _RE_TEN_OB.match(token)
    if m:
        return f"OB{m.group(1)}"
    m = _RE_ALIAS_DASH.match(token)
    if m:
        # "-Nb" / "-N" mean draw-bend by convention (down bend)
        return f"{m.group(1)}d-1"
    m = _RE_ALIAS_QUOTE.match(token)
    if m:
        return f"{m.group(1)}d-{len(m.group(2))}"
    return None


def _canonical_chromatic(token: str) -> str | None:
    m = _RE_CHROM.match(token)
    if not m:
        return None
    return f"{m.group(1)}{m.group(2)}{'s' if m.group(3) else ''}"


def _classify(token: str) -> str | None:
    canon = _canonical_ten_hole(token)
    if canon is not None and canon in _TENHOLE_TAB_TO_MIDI:
        return "ten-hole"
    canon = _canonical_chromatic(token)
    if canon is not None and canon in _CHROM_TAB_TO_MIDI:
        return "chromatic"
    if _to_note_name_midi(token) is not None:
        return "note-names"
    return None


def parse_tab(text: str, fmt: str = "auto", format_version: str = "1") -> list[Note]:
    """Parse tab or note-name text into a note stream (1 beat per note).

    fmt: auto | ten-hole | chromatic | note-names. format_version is reserved
    for the standard tab format the user will define later.
    """
    if fmt not in FORMATS:
        raise EngineError(ERR_FORMAT, f"unknown tab format: {fmt}")
    toks = _tokens(text)
    if not toks:
        raise EngineError(ERR_FORMAT, "输入为空")

    if fmt == "auto":
        kinds = [_classify(t) for t in toks]
        bad = next((t for t, k in zip(toks, kinds) if k is None), None)
        if bad is not None:
            raise EngineError(
                ERR_FORMAT,
                f"无法识别的记号 '{bad}'（第 {toks.index(bad) + 1} 个 token）")
        if all(k == "ten-hole" for k in kinds):
            kind = "ten-hole"
        elif all(k == "chromatic" for k in kinds):
            kind = "chromatic"
        elif all(k == "note-names" for k in kinds):
            kind = "note-names"
        else:
            raise EngineError(ERR_FORMAT, "混合了多种记法，请选择输入格式")
    else:
        kind = "note-names" if fmt == "note-names" else fmt

    midis = []
    for i, t in enumerate(toks):
        if kind == "ten-hole":
            canon = _canonical_ten_hole(t)
            midi = _TENHOLE_TAB_TO_MIDI.get(canon) if canon else None
        elif kind == "chromatic":
            canon = _canonical_chromatic(t)
            midi = _CHROM_TAB_TO_MIDI.get(canon) if canon else None
        else:
            midi = _to_note_name_midi(t)
        if midi is None:
            raise EngineError(
                ERR_FORMAT,
                f"无法识别的记号 '{t}'（第 {i + 1} 个 token）")
        midis.append(midi)

    notes = []
    pos = 0.0
    for m in midis:
        notes.append(Note(midi=m, start=pos, duration=1.0, measure=int(pos // 4) + 1))
        pos += 1.0
    return notes


def tab_text_to_voice(text: str, fmt: str = "auto") -> Voice:
    return Voice("tab", parse_tab(text, fmt))
