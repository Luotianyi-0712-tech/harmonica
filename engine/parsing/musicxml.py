"""MusicXML (score-partwise) parser."""
from __future__ import annotations

import xml.etree.ElementTree as ET

from ..model import EngineError, Note, Score, Voice, ERR_FORMAT, ERR_NO_VOICES

_STEP = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def _clamp(midi: int, warnings: list[str]) -> int:
    if midi < 12 or midi > 108:
        warnings.append(f"note out of range clamped to C1-C8: {midi}")
        return min(max(midi, 12), 108)
    return midi


def parse(data: bytes) -> Score:
    try:
        root = ET.fromstring(data)
    except ET.ParseError as exc:
        raise EngineError(ERR_FORMAT, f"MusicXML parse error: {exc}") from exc
    if not root.tag.endswith("score-partwise"):
        raise EngineError(ERR_FORMAT, "expected a score-partwise document")

    score = Score()
    part_names: dict[str, str] = {}
    for pl in root.findall("./part-list/score-part"):
        pid = pl.get("id") or ""
        part_names[pid] = (pl.findtext("part-name") or pid).strip()

    divisions = 1
    fifths = 0
    mode = "major"
    meter = "4/4"
    voices: dict[tuple[str, str], list[Note]] = {}
    order: list[tuple[str, str]] = []

    for part in root.findall("part"):
        pid = part.get("id") or ""
        pos = 0.0
        for measure in part.findall("measure"):
            mnum = int(measure.get("number", "0") or 0)
            for el in measure:
                if el.tag == "attributes":
                    d = el.findtext("divisions")
                    if d is not None:
                        divisions = max(1, int(d))
                    key = el.find("key")
                    if key is not None:
                        f = key.findtext("fifths")
                        if f is not None:
                            fifths = int(f)
                        mo = key.findtext("mode")
                        if mo:
                            mode = "minor" if mo.lower().startswith("min") else "major"
                    tm = el.find("time")
                    if tm is not None:
                        beats = tm.findtext("beats")
                        beat_type = tm.findtext("beat-type")
                        if beats and beat_type:
                            meter = f"{beats}/{beat_type}"
                elif el.tag == "backup":
                    pos -= float(el.findtext("duration") or "0") / divisions
                elif el.tag == "forward":
                    pos += float(el.findtext("duration") or "0") / divisions
                elif el.tag == "note":
                    dur = float(el.findtext("duration") or "0") / divisions
                    vkey = el.findtext("voice") or "1"
                    key_full = (pid, vkey)
                    if key_full not in voices:
                        voices[key_full] = []
                        order.append(key_full)
                    nlist = voices[key_full]
                    is_chord = el.find("chord") is not None
                    is_grace = el.find("grace") is not None
                    tie_stop = any(t.get("type") == "stop" for t in el.findall("tie"))
                    if is_chord and nlist:
                        start = nlist[-1].start
                    else:
                        start = pos
                    if el.find("rest") is not None:
                        pos += dur
                        continue
                    pitch = el.find("pitch")
                    if pitch is None or is_grace:
                        pos += dur
                        continue
                    step = pitch.findtext("step") or "C"
                    alter = int(pitch.findtext("alter") or "0")
                    octv = int(pitch.findtext("octave") or "4")
                    midi = _clamp(12 * (octv + 1) + _STEP[step] + alter, score.warnings)
                    if tie_stop and nlist:
                        nlist[-1].duration += dur
                    else:
                        nlist.append(Note(midi=midi, start=start, duration=dur,
                                          voice_index=0, measure=mnum))
                    if not is_chord:
                        pos += dur

    if not order:
        raise EngineError(ERR_NO_VOICES, "score contains no voices")
    for vi, (pid, vkey) in enumerate(order):
        notes = voices[(pid, vkey)]
        if not notes:
            continue
        for n in notes:
            n.voice_index = vi
        score.voices.append(Voice(name=f"{part_names.get(pid, pid)}.{vkey}", notes=notes))
    if not score.voices:
        raise EngineError(ERR_NO_VOICES, "score contains no notes")
    score.fifths = fifths
    score.mode = mode
    score.meter = meter
    return score
