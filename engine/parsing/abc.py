"""Minimal ABC parser (single voice, major/minor keys).

Octave convention per ABC 2.1 section 4.1: middle C = lowercase c (C4);
uppercase C = C3; apostrophes raise, commas lower.

v2 adds bar-line measure numbers, tempo (Q:) and explicit-key/time flags. It is
intentionally small: MUSICXML/MIDI are the production inputs, ABC is a helper.
"""
from __future__ import annotations

from ..model import EngineError, Note, Score, Voice, ERR_NO_VOICES
from ..score import beats_per_measure
from ..tables import PC_TO_FIFTHS

_STEP = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
_KEY_PC = {"C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4,
           "F": 5, "F#": 6, "Gb": 6, "G": 7, "G#": 8, "Ab": 8, "A": 9,
           "A#": 10, "Bb": 10, "B": 11}
_SKIP = set(" \t():;{}\\")
# ``|`` is handled explicitly for measure numbers, not skipped.


def _default_unit(meter: str) -> float:
    if meter.startswith("C"):
        return 0.5
    try:
        beats = float(meter.split("/")[0])
        unit_type = float(meter.split("/")[1])
        if beats / unit_type < 0.75:
            return 0.25
        return 0.5
    except (ValueError, IndexError):
        return 0.5


def _parse_unit(value: str) -> float:
    try:
        num, den = value.strip().split("/")
        return (float(num) / float(den)) * 4.0
    except (ValueError, IndexError):
        return 0.5


def _parse_key(field: str) -> tuple[int, str]:
    f = field.strip().split()[0] if field.strip() else "C"
    if len(f) >= 2 and f[1] in "#b":
        tonic, rest = f[:2], f[2:]
    else:
        tonic, rest = f[:1], f[1:]
    mode = "major"
    if rest.lower() in ("m", "min", "minor"):
        mode = "minor"
    pc = _KEY_PC.get(tonic, 0)
    if mode == "minor":
        pc = (pc + 3) % 12
    return PC_TO_FIFTHS[pc], mode


def _parse_tempo(field: str) -> int | None:
    # Q:1/4=120 or Q:"Allegro" 1/4=120
    for tok in field.replace('"', " ").split():
        if "=" in tok:
            try:
                bpm = float(tok.split("=", 1)[1])
                return max(20, min(400, int(round(bpm))))
            except ValueError:
                continue
    return None


def parse(data: bytes) -> Score:
    text = data.decode("utf-8", errors="replace")
    score = Score()
    score.source = {"kind": "abc"}
    meter = "4/4"
    unit = None
    fifths = 0
    mode = "major"
    tempo: int | None = None
    in_body = False
    body = []
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith("%"):
            continue
        if len(s) >= 2 and s[1] == ":" and s[0].isalpha():
            f, _, v = s.partition(":")
            if f == "K":
                fifths, mode = _parse_key(v)
                in_body = True
            elif f == "T" and not score.title:
                score.title = v.strip()
            elif f == "M":
                meter = v.strip()
            elif f == "L":
                unit = _parse_unit(v)
            elif f == "Q":
                tempo = _parse_tempo(v)
        elif in_body:
            body.append(s)
    if unit is None:
        unit = _default_unit(meter)
    if meter.startswith("C"):
        score.meter = "2/2" if meter.startswith("C|") else "4/4"
    else:
        score.meter = meter
    score.tempo = tempo or 90
    score.key_explicit = True
    score.time_explicit = True

    notes: list[Note] = []
    pos = 0.0
    measure = 1
    content_in_bar = False
    saw_barline = False
    chord_start = None
    chord_last_dur = None
    i = 0
    chars = "".join(body)
    while i < len(chars):
        c = chars[i]
        if c == "|":
            # ``||``, ``|]`` etc. are one barline, not one barline per ``|``.
            # A leading repeat mark (``|:`` / ``[|``) does not end a bar.
            if content_in_bar:
                measure += 1
            content_in_bar = False
            saw_barline = True
            i += 1
            while i < len(chars) and chars[i] in "|]":
                i += 1
            continue
        if c == "[" and i + 1 < len(chars) and chars[i + 1] == "|":
            if content_in_bar:
                measure += 1
            content_in_bar = False
            saw_barline = True
            i += 2
            while i < len(chars) and chars[i] in "|]":
                i += 1
            continue
        if c == ":":
            # repeat marks: |: and :|
            i += 1
            continue
        if c in _SKIP:
            i += 1
            continue
        if c == "[":
            chord_start = pos
            chord_last_dur = None
            i += 1
            continue
        if c == "]":
            if chord_last_dur is not None:
                pos += chord_last_dur
            chord_start = None
            chord_last_dur = None
            i += 1
            continue
        accidental = 0
        if c in "^_=":
            accidental = {"^": 1, "_": -1, "=": 0}[c]
            i += 1
            if i >= len(chars):
                break
            c = chars[i]
        if c == "z":
            i += 1
            length = 1.0
            num = ""
            while i < len(chars) and chars[i].isdigit():
                num += chars[i]
                i += 1
            if num:
                length = float(num)
            if i < len(chars) and chars[i] == "/":
                i += 1
                num = ""
                while i < len(chars) and chars[i].isdigit():
                    num += chars[i]
                    i += 1
                length /= float(num) if num else 2
            pos += unit * length
            content_in_bar = True
            continue
        if c.isalpha():
            upper = c.isupper()
            pc = _STEP[c.upper()] + accidental
            i += 1
            octv = 4 if not upper else 3
            while i < len(chars) and chars[i] in ",'":
                if chars[i] == "'":
                    octv += 1
                else:
                    octv -= 1
                i += 1
            length = 1.0
            num = ""
            while i < len(chars) and chars[i].isdigit():
                num += chars[i]
                i += 1
            if num:
                length = float(num)
            if i < len(chars) and chars[i] == "/":
                i += 1
                num = ""
                while i < len(chars) and chars[i].isdigit():
                    num += chars[i]
                    i += 1
                length /= float(num) if num else 2
            dur = unit * length
            midi = 12 * (octv + 1) + pc
            start = chord_start if chord_start is not None else pos
            notes.append(Note(midi=midi, start=start, duration=dur,
                              measure=measure))
            if chord_start is not None:
                chord_last_dur = dur
            else:
                pos += dur
            content_in_bar = True
        else:
            i += 1
    if not notes:
        raise EngineError(ERR_NO_VOICES, "ABC contains no notes")
    bar = beats_per_measure(score.meter)
    if not saw_barline:
        # No explicit barlines: derive measure numbers from meter + start.
        for n in notes:
            n.measure = int((n.start + 1e-9) / bar) + 1
    else:
        for n in notes:
            if n.measure <= 0:
                n.measure = int((n.start + 1e-9) / bar) + 1
    score.voices = [Voice("abc", notes)]
    score.fifths = fifths
    score.mode = mode
    return score
