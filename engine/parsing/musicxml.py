"""MusicXML (score-partwise) parser, v2.

Reads tempo, ties (including cross-measure), tuplets, pickup measures, grace
notes (skipped without advancing), multiple parts/voices/staves, chords,
backup/forward and composer/title. Repeat/ending marks are recorded as warnings
and, where possible, as ``Measure.barline``/``Measure.ending`` markers; the
measure table is materialized here so ``normalize`` keeps those marks.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET

from ..model import EngineError, Note, Score, Voice, ERR_FORMAT, ERR_NO_VOICES
from ..score import beats_per_measure, build_measures, measure_for

_STEP = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def _clamp(midi: int, warnings: list[str]) -> int:
    if midi < 12 or midi > 108:
        warnings.append(f"note out of range clamped to C1-C8: {midi}")
        return min(max(midi, 12), 108)
    return midi


def _tie_types(note) -> tuple[bool, bool]:
    start = stop = False
    for t in note.findall("tie"):
        typ = (t.get("type") or "").lower()
        start = start or typ == "start"
        stop = stop or typ == "stop"
    for t in note.findall("notations/tied"):
        typ = (t.get("type") or "").lower()
        start = start or typ == "start"
        stop = stop or typ == "stop"
    return start, stop


def _tuplet(note) -> tuple[int, int] | None:
    tm = note.find("time-modification")
    if tm is None:
        return None
    try:
        actual = int(tm.findtext("actual-notes") or 0)
        normal = int(tm.findtext("normal-notes") or 0)
    except ValueError:
        return None
    if actual > 0 and normal > 0 and actual != normal:
        return (actual, normal)
    return None


def _bpm(value) -> int | None:
    try:
        return max(20, min(400, int(round(float(value)))))
    except (TypeError, ValueError):
        return None


def _barline_mark(el) -> tuple[str | None, int | None]:
    """Map one ``<barline>`` element to ``(Measure.barline, Measure.ending)``.

    Convert the handful of values v2 understands; anything else stays None and
    is still reported through a warning by the caller.
    """
    bar: str | None = None
    repeat = el.find("repeat")
    if repeat is not None:
        direction = (repeat.get("direction") or "").lower()
        if direction == "forward":
            bar = "repeat_start"
        elif direction == "backward":
            bar = "repeat_end"
    if bar is None:
        style = (el.findtext("bar-style") or "").strip().lower()
        if style in ("light-heavy", "heavy", "heavy-heavy"):
            bar = "end"
        elif style == "light-light":
            bar = "double"
    ending: int | None = None
    end_el = el.find("ending")
    if end_el is not None:
        typ = (end_el.get("type") or "").lower()
        if typ == "start":
            try:
                ending = int(end_el.get("number") or 1)
            except ValueError:
                ending = 1
        elif typ in ("stop", "discontinue"):
            ending = 0
    return bar, ending


def parse(data: bytes) -> Score:
    try:
        root = ET.fromstring(data)
    except ET.ParseError as exc:
        raise EngineError(ERR_FORMAT, f"MusicXML parse error: {exc}") from exc
    if not root.tag.endswith("score-partwise"):
        raise EngineError(ERR_FORMAT, "expected a score-partwise document")

    score = Score()
    score.source = {"kind": "musicxml"}
    title = root.findtext("./work/work-title") or root.findtext("movement-title")
    if title:
        score.title = title.strip()
    composer = root.find("./identification/creator[@type='composer']")
    if composer is not None and composer.text:
        score.composer = composer.text.strip()

    part_names: dict[str, str] = {}
    for pl in root.findall("./part-list/score-part"):
        pid = pl.get("id") or ""
        part_names[pid] = (pl.findtext("part-name") or pid).strip()

    divisions = 1
    fifths = 0
    mode = "major"
    meter = "4/4"
    key_explicit = False
    time_explicit = False
    key_changes = 0
    meter_changes = 0
    tempo: int | None = None
    tempo_changes = 0

    voices: dict[tuple[str, str, str], list[Note]] = {}
    order: list[tuple[str, str, str]] = []
    last_start: dict[tuple[str, str, str], float] = {}
    pickup_beats = 0.0
    max_end = 0.0
    # measure sequence index -> (barline, ending); first part wins.
    barline_marks: dict[int, tuple[str, int]] = {}

    for part_i, part in enumerate(root.findall("part")):
        pid = part.get("id") or ""
        pos = 0.0
        for m_idx, measure in enumerate(part.findall("measure")):
            mnum = int(measure.get("number", "0") or 0)
            measure_start = pos
            for el in measure:
                if el.tag == "attributes":
                    d = el.findtext("divisions")
                    if d is not None:
                        divisions = max(1, int(d))
                    key = el.find("key")
                    if key is not None:
                        f = key.findtext("fifths")
                        if f is not None:
                            if not key_explicit:
                                fifths = int(f)
                                key_explicit = True
                            elif int(f) != fifths:
                                key_changes += 1
                        mo = key.findtext("mode")
                        if mo:
                            new_mode = "minor" if mo.lower().startswith("min") else "major"
                            if new_mode != mode:
                                mode = new_mode
                    tm = el.find("time")
                    if tm is not None:
                        beats = tm.findtext("beats")
                        beat_type = tm.findtext("beat-type")
                        if beats and beat_type:
                            new_meter = f"{beats}/{beat_type}"
                            if not time_explicit:
                                meter = new_meter
                                time_explicit = True
                            elif new_meter != meter:
                                meter_changes += 1
                elif el.tag == "backup":
                    pos -= float(el.findtext("duration") or "0") / divisions
                    if pos < 0:
                        pos = 0.0
                elif el.tag == "forward":
                    pos += float(el.findtext("duration") or "0") / divisions
                elif el.tag == "direction":
                    # ``<sound tempo>`` is authoritative when present.
                    snd = el.find("sound")
                    bpm = _bpm(snd.get("tempo")) if snd is not None else None
                    if bpm is not None:
                        tempo_changes += 1
                        if tempo is None:
                            tempo = bpm
                    else:
                        # Standard MusicXML nests <metronome> under
                        # <direction-type>; also accept the flat form.
                        met = el.find("direction-type/metronome/per-minute")
                        if met is None:
                            met = el.find("metronome/per-minute")
                        bpm = _bpm(met.text) if met is not None else None
                        if bpm is not None:
                            tempo_changes += 1
                            if tempo is None:
                                tempo = bpm
                    words = el.findtext("direction-type/words")
                    if words and ("repeat" in words.lower() or "d.c." in words.lower()):
                        score.warnings.append(f"m{mnum}: 方向标记 '{words.strip()}' 暂不展开")
                elif el.tag == "sound":
                    bpm = _bpm(el.get("tempo"))
                    if bpm is not None:
                        tempo_changes += 1
                        if tempo is None:
                            tempo = bpm
                elif el.tag == "barline":
                    bar, ending_num = _barline_mark(el)
                    if part_i == 0 and (bar is not None or ending_num is not None):
                        old_bar, old_ending = barline_marks.get(m_idx, ("single", 0))
                        barline_marks[m_idx] = (
                            bar if bar is not None else old_bar,
                            ending_num if ending_num is not None else old_ending,
                        )
                    if el.find("repeat") is not None:
                        score.warnings.append(f"m{mnum}: 反复记号暂只记录，不展开")
                    if el.find("ending") is not None:
                        score.warnings.append(f"m{mnum}: 跳房子记号暂不展开")
                elif el.tag == "note":
                    dur = float(el.findtext("duration") or "0") / divisions
                    voice = el.findtext("voice") or "1"
                    staff = el.findtext("staff") or "1"
                    key_full = (pid, staff, voice)
                    if key_full not in voices:
                        voices[key_full] = []
                        order.append(key_full)
                    nlist = voices[key_full]
                    is_chord = el.find("chord") is not None
                    is_grace = el.find("grace") is not None
                    is_cue = el.find("cue") is not None
                    tie_start, tie_stop = _tie_types(el)
                    last = last_start.get(key_full)
                    if is_chord and last is not None:
                        start = last
                    else:
                        start = pos
                    if is_grace:
                        # Ornaments/grace notes do not advance the beat position.
                        continue
                    if el.find("rest") is not None:
                        if not is_chord:
                            pos += dur
                        continue
                    pitch = el.find("pitch")
                    if pitch is None or is_cue:
                        if not is_chord:
                            pos += dur
                        continue
                    step = pitch.findtext("step") or "C"
                    alter = int(pitch.findtext("alter") or "0")
                    octv = int(pitch.findtext("octave") or "4")
                    midi = _clamp(12 * (octv + 1) + _STEP[step] + alter, score.warnings)
                    if tie_stop and nlist:
                        # A tie stop closes the matching still-open note of the
                        # same pitch in this voice (chords keep one chain per
                        # pitch). A stop with no open note is treated as a new
                        # note so malformed/chord-ordered input cannot corrupt
                        # an unrelated pitch.
                        prev = None
                        for candidate in reversed(nlist):
                            if candidate.midi == midi and candidate.tie_to_next:
                                prev = candidate
                                break
                        if prev is not None:
                            end = start + dur
                            prev.duration = max(prev.duration, end - prev.start)
                            # A tie chain (stop+start on the middle note) keeps
                            # the following note tied.
                            prev.tie_to_next = tie_start
                            if not is_chord:
                                pos += dur
                            last_start[key_full] = start
                            continue
                        score.warnings.append(
                            f"m{mnum}: tie stop 无同音未结束音，按新音处理")
                    note = Note(midi=midi, start=start, duration=dur,
                                voice_index=0, measure=mnum,
                                tie_to_next=tie_start,
                                tuplet=_tuplet(el))
                    nlist.append(note)
                    last_start[key_full] = start
                    if not is_chord:
                        pos += dur
            # pickup: first measure shorter than the meter (explicit or not)
            if m_idx == 0 and pickup_beats == 0.0:
                span = pos - measure_start
                if span > 0 and span < beats_per_measure(meter) - 1e-6:
                    pickup_beats = span
        max_end = max(max_end, pos)

    if not order:
        raise EngineError(ERR_NO_VOICES, "score contains no voices")
    for vi, key_full in enumerate(order):
        notes = voices[key_full]
        if not notes:
            continue
        pid, staff, voice = key_full
        name = part_names.get(pid, pid) + f".{voice}"
        if staff != "1":
            name += f".s{staff}"
        for n in notes:
            n.voice_index = vi
        notes.sort(key=lambda n: (n.start, n.midi))
        score.voices.append(Voice(name=name, notes=notes))
    if not score.voices:
        raise EngineError(ERR_NO_VOICES, "score contains no notes")

    # Materialize the measure table now so barline/ending marks from the source
    # survive normalize() (which keeps an explicit measure table). The table is
    # built with the same deterministic rules as engine.score.normalize.
    end = max_end
    for v in score.voices:
        for n in v.notes:
            end = max(end, n.start + n.duration)
    if end > 0:
        score.measures = build_measures(end, meter, pickup_beats)
        for idx, (bar, ending_num) in barline_marks.items():
            if 0 <= idx < len(score.measures):
                if bar:
                    score.measures[idx].barline = bar
                if ending_num is not None:
                    score.measures[idx].ending = ending_num
        for v in score.voices:
            for n in v.notes:
                m = measure_for(score, n.start)
                if m is not None:
                    n.measure = m.number

    score.fifths = fifths
    score.mode = mode
    score.meter = meter
    score.tempo = tempo or 90
    score.pickup_beats = pickup_beats
    score.key_explicit = key_explicit
    score.time_explicit = time_explicit
    if key_changes:
        score.warnings.append(f"乐曲含 {key_changes} 次调号变化，v2 暂用首个调号")
    if meter_changes:
        score.warnings.append(f"乐曲含 {meter_changes} 次拍号变化，v2 暂用首个拍号")
    if tempo_changes > 1:
        score.warnings.append(f"乐曲含 {tempo_changes} 个速度标记，v2 暂用首个速度")
    return score
