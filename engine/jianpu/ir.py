"""Jianpu (数字简谱) intermediate representation, v2.

This is the semantic layer: ``Score/melody -> JianpuEvent[]``. It carries every
engraving cue the layout needs (degree, accidental, octave dots, duration
symbols, ties, tuplets, rests, bars) but never draws anything.

Conventions (aligned with ``engine.durations`` / ``engine.numbertab``):
- degree 1 = the key's tonic; for minor, jianpu uses the **relative major**
  (A minor -> 1=C, tonic is 6), per GB/T 46845-2025 and domestic practice.
- octave dots count octaves away from ``PitchContext.ref_midi``; the default
  auto context centers the melody so ordinary songs have few dots.
- durations are quarter-note units, decomposed through the single
  ``engine.durations`` table; long/complex values become tied symbol chains.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, replace

from ..durations import (DurationSymbol, beat_group_index, decompose,
                         decompose_rest, meter_beats, notate as _notate,
                         value_of)
from ..model import Measure, Note, Score
from ..score import build_measures, beats_per_measure
from ..tables import (DEGREE_ACC, FIFTHS_TO_PC, KEY_NAMES, PC_TO_FIFTHS)


def _spell_table(mode: str) -> dict[int, tuple[str, str]]:
    """rel pitch class -> (digit, accidental). Minor spells raised 7 as #5."""
    table = {rel: (text[-1], text[:-1]) for rel, text in DEGREE_ACC.items()}
    if mode == "minor":
        table[8] = ("5", "#")   # harmonic minor leading tone
    return table


_MAJOR_SPELL = _spell_table("major")
_MINOR_SPELL = _spell_table("minor")


@dataclass(frozen=True)
class PitchContext:
    """Tonic + octave reference for jianpu digits."""

    tonic_pc: int = 0
    ref_midi: int = 60
    mode: str = "major"

    @classmethod
    def auto(cls, melody: list[Note], tonic_pc: int,
             mode: str = "major") -> "PitchContext":
        """Pick the octave reference with the fewest octave dots.

        Default is 1=C4 (``60 + tonic_pc``); candidates are the same tonic in
        other octaves. Ties prefer the default, then the lower reference, so
        ordinary melodies (e.g. 《小星星》 C4-C5) stay plain instead of being
        wrapped in low-octave marks.
        """
        pc = tonic_pc % 12
        base = 60 + pc
        mids = [n.midi for n in melody if not n.is_rest]
        if not mids:
            return cls(tonic_pc, base, mode)

        def dots(ref: int) -> int:
            return sum(abs((m - ref) // 12) for m in mids)

        candidates = [12 * octave + pc for octave in range(2, 9)]
        best = min(candidates, key=lambda ref: (dots(ref), abs(ref - base), ref))
        return cls(tonic_pc, best, mode)

    def degree_of(self, midi: int) -> tuple[str, int, str]:
        return degree_of(midi, self.tonic_pc, mode=self.mode,
                         tonic_ref_midi=self.ref_midi)


@dataclass
class JianpuEvent:
    """One engraving slot: a note, a rest, or a held continuation."""

    degree: str            # "1".."7", "0" (rest), "-" (tie continuation)
    acc: str = ""
    oct: int = 0
    beats: float = 1.0
    underlines: int = 0
    dashes: int = 0
    dots: int = 0
    beam_group: int = -1
    tie: bool = False
    measure: int = 0
    midi: int | None = None
    low_conf: bool = False
    # v2
    tuplet: tuple[int, int] | None = None
    tie_to_next: bool = False
    tie_from_prev: bool = False
    event_index: int = -1
    barline: str = "single"      # single|double|end|repeat_start|repeat_end
    ending: int = 0
    confidence: float = 1.0
    lyric: str = ""

    @property
    def is_rest(self) -> bool:
        return self.degree == "0"

    @property
    def is_hold(self) -> bool:
        return self.degree == "-"

    @property
    def marks(self) -> tuple[int, int, int]:
        return (self.underlines, self.dashes, self.dots)


@dataclass
class JianpuScore:
    title: str = ""
    tonic_pc: int = 0
    key_label: str = ""
    mode: str = "major"
    meter: str = "4/4"
    tempo: int = 90
    events: list[JianpuEvent] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    # v2
    composer: str = ""
    pickup_beats: float = 0.0
    measure_list: list[Measure] = field(default_factory=list)
    ref_midi: int = 60
    source: dict = field(default_factory=dict)

    def measures(self) -> list[list[JianpuEvent]]:
        order: list[int] = []
        buckets: dict[int, list[JianpuEvent]] = {}
        for e in self.events:
            if e.measure not in buckets:
                buckets[e.measure] = []
                order.append(e.measure)
            buckets[e.measure].append(e)
        return [buckets[m] for m in order]


def notate(beats: float) -> tuple[int, int, int]:
    """Legacy helper; new code uses durations.decompose (tie chains)."""
    return _notate(beats)


def degree_of(midi: int, tonic_pc: int, *,
              tonic_ref_midi: int | None = None,
              mode: str = "major") -> tuple[str, int, str]:
    """Return (degree digit, octave layer, accidental) for a MIDI note."""
    rel = (midi - tonic_pc) % 12
    digit, acc = (_MINOR_SPELL if mode == "minor" else _MAJOR_SPELL).get(
        rel, ("?", ""))
    ref = tonic_ref_midi if tonic_ref_midi is not None else 60 + tonic_pc
    return digit, int((midi - ref) // 12), acc


def _split_at_measures(notes: list[Note], measures: list[Measure]) -> list[list[Note]]:
    """Split pitched notes so no note crosses a bar line.

    Returns one list per measure; a split note becomes two Notes with the same
    pitch/id and tie flags set. Callers add rests afterwards.
    """
    buckets: list[list[Note]] = [[] for _ in measures]
    if not measures:
        return [list(notes)]
    for n in sorted(notes, key=lambda x: (x.start, x.midi)):
        start = n.start
        end = n.start + n.duration
        first = True
        for i, m in enumerate(measures):
            if end <= m.start + 1e-9 or start >= m.end - 1e-9:
                continue
            seg_start = max(start, m.start)
            seg_end = min(end, m.end)
            if seg_end - seg_start <= 1e-9:
                continue
            piece = Note(midi=n.midi, start=seg_start,
                         duration=seg_end - seg_start,
                         voice_index=n.voice_index, measure=m.number,
                         is_melody=n.is_melody, ornament=n.ornament,
                         id=n.id, tie_from_prev=(not first) or n.tie_from_prev,
                         tie_to_next=(seg_end < end - 1e-9) or n.tie_to_next,
                         is_rest=False, confidence=n.confidence,
                         tuplet=n.tuplet)
            buckets[i].append(piece)
            first = False
            if seg_end >= end - 1e-9:
                break
    return buckets


def _is_power_of_two(value: float) -> bool:
    if value <= 0:
        return False
    k = math.log2(value)
    return abs(k - round(k)) < 1e-6


def _detect_triplets(notes: list[Note]) -> None:
    """Mark 3 equal consecutive notes summing to 2^k as ``tuplet(3, 2)``.

    MIDI/ABC do not carry tuplet metadata, so the rhythm has to be recognised
    here. Notes with an explicit ``tuplet`` (MusicXML) or cross-bar ties are
    left alone; a failed recognition surfaces later as the measure-sum
    warning from :func:`_validate`.
    """
    notes.sort(key=lambda n: (n.start, n.midi))
    i = 0
    while i + 2 < len(notes):
        trio = notes[i:i + 3]
        d = trio[0].duration
        equal = all(abs(n.duration - d) < 1e-6 for n in trio)
        contiguous = all(
            abs(trio[k + 1].start - (trio[k].start + trio[k].duration)) < 1e-6
            for k in range(2))
        clean = all(n.tuplet is None and not n.tie_to_next and not n.tie_from_prev
                    for n in trio)
        if equal and contiguous and clean and _is_power_of_two(d * 3.0):
            for n in trio:
                n.tuplet = (3, 2)
            i += 3
        else:
            i += 1


def _split_rests(rests: list[Note],
                 measures: list[Measure]) -> list[list[Note]]:
    """Split rest events at bar lines (rests never carry ties)."""
    buckets: list[list[Note]] = [[] for _ in measures]
    if not measures:
        return [list(rests)]
    for n in rests:
        start = max(n.start, measures[0].start)
        end = min(n.start + n.duration, measures[-1].end)
        for i, m in enumerate(measures):
            if end <= m.start + 1e-9 or start >= m.end - 1e-9:
                continue
            seg_start = max(start, m.start)
            seg_end = min(end, m.end)
            if seg_end - seg_start <= 1e-9:
                continue
            buckets[i].append(Note(midi=0, start=seg_start,
                                   duration=seg_end - seg_start,
                                   measure=m.number, is_rest=True))
            if seg_end >= end - 1e-9:
                break
    return buckets


def _append_note_events(out: list[JianpuEvent], note: Note, ctx: PitchContext,
                        measure: int, *, next_index: int) -> int:
    digit, octv, acc = ctx.degree_of(note.midi)
    symbols = decompose(note.duration, tuplet=note.tuplet)
    if not symbols:
        return next_index
    for i, sym in enumerate(symbols):
        ev = JianpuEvent(
            degree=digit, acc=acc, oct=octv, beats=sym.beats,
            underlines=sym.underlines, dashes=sym.dashes, dots=sym.dots,
            measure=measure, midi=note.midi,
            tuplet=sym.tuplet or note.tuplet,
            tie_from_prev=(i > 0) or note.tie_from_prev,
            tie_to_next=(i < len(symbols) - 1) or note.tie_to_next,
            event_index=next_index,
            confidence=getattr(note, "confidence", 1.0),
            low_conf=getattr(note, "confidence", 1.0) < 0.6,
        )
        ev.tie = ev.tie_to_next
        out.append(ev)
        next_index += 1
    return next_index


def _append_rest_events(out: list[JianpuEvent], start: float, duration: float,
                        measure: int, *, next_index: int) -> int:
    for sym in decompose_rest(duration):
        ev = JianpuEvent(degree="0", beats=sym.beats,
                         underlines=sym.underlines, dashes=sym.dashes,
                         dots=sym.dots, measure=measure,
                         event_index=next_index)
        out.append(ev)
        next_index += 1
    return next_index


def _assign_beam_groups(events: list[JianpuEvent], meter: str) -> None:
    gid = 0
    i = 0
    while i < len(events):
        if events[i].underlines <= 0 or events[i].is_rest:
            i += 1
            continue
        m = events[i].measure
        start = _running_beat(events, i, m)
        group = beat_group_index(meter, start)
        j = i
        while (j < len(events) and events[j].measure == m
               and events[j].underlines > 0 and not events[j].is_rest):
            off = _running_beat(events, j, m)
            if j > i and beat_group_index(meter, off) != group:
                break
            events[j].beam_group = gid
            j += 1
        if j == i + 1:
            events[i].beam_group = -1
        gid += 1
        i = j


def _running_beat(events: list[JianpuEvent], index: int, measure: int) -> float:
    return sum(e.beats for e in events[:index] if e.measure == measure)


def _validate(score: JianpuScore) -> list[str]:
    warnings: list[str] = []
    sums: dict[int, float] = {}
    for e in score.events:
        sums[e.measure] = sums.get(e.measure, 0.0) + e.beats
    expected = {m.number: m.beats for m in score.measure_list}
    if not expected:
        expected = {m: beats_per_measure(score.meter) for m in sums}
    for m in sorted(expected):
        got = sums.get(m, 0.0)
        if abs(got - expected[m]) > 1e-6:
            warnings.append(f"m{m} beats={got:g} != {expected[m]:g}")
    return warnings


def canonical_key_name(name: str) -> str:
    """Chinese jianpu puts the accidental before the letter: Bb -> bB, F# -> #F."""
    name = (name or "").strip()
    name = name.split("（")[0].split("(")[0].strip()
    if name.endswith("m") and len(name) <= 3:
        name = name[:-1]
    if len(name) >= 2 and name[0] in "ABCDEFG" and name[1] in "b#":
        name = name[1] + name[0]
    return name


def _key_name(tonic_pc: int) -> str:
    return canonical_key_name(KEY_NAMES.get(PC_TO_FIFTHS.get(tonic_pc % 12, 0), "C"))


def from_melody(melody: list[Note], tonic_pc: int, *,
                title: str = "", composer: str = "", key_label: str = "",
                mode: str = "major", meter: str = "4/4", tempo: int = 90,
                measures: list[Measure] | None = None,
                pickup_beats: float = 0.0,
                tonic_ref_midi: int | None = None,
                rests: list[Note] | None = None,
                include_rests: bool = True) -> JianpuScore:
    """Build the jianpu IR from the single M1 melody line.

    ``melody`` is the chord-collapsed melody from ``engine.melody`` (one note per
    onset). Notes crossing bar lines are split and tied; gaps become rests (from
    ``engine.melody.melody_rests`` when the caller passes ``rests``, otherwise
    filled measure by measure). Three equal notes that add up to a power of two
    are recognised as ``tuplet(3, 2)`` even when the input has no tuplet info.
    """
    melody = sorted((n for n in melody if not n.is_rest),
                    key=lambda n: (n.start, n.midi))
    ctx = PitchContext(tonic_pc, tonic_ref_midi, mode)         if tonic_ref_midi is not None else PitchContext.auto(melody, tonic_pc, mode)
    key_label = canonical_key_name(key_label) if key_label else _key_name(tonic_pc)
    rest_list = [r for r in (rests or []) if r.is_rest or r.midi == 0]
    total = max([n.start + n.duration for n in melody]
                + [r.start + r.duration for r in rest_list] + [0.0])
    ms = list(measures or [])
    if not ms:
        ms = build_measures(total, meter, pickup_beats=pickup_beats)
    per_measure = _split_at_measures(melody, ms)
    for bucket in per_measure:
        _detect_triplets(bucket)
    if include_rests and rests is not None:
        rest_buckets = _split_rests(rest_list, ms)
    else:
        rest_buckets = None

    events: list[JianpuEvent] = []
    idx = 0
    for mi, (m, notes) in enumerate(zip(ms, per_measure)):
        notes.sort(key=lambda n: n.start)
        if rest_buckets is not None:
            items: list[tuple[float, int, Note]] = (
                [(n.start, 0, n) for n in notes]
                + [(r.start, 1, r) for r in rest_buckets[mi]])
            items.sort(key=lambda t: (t[0], t[1]))
            for start, kind, note in items:
                if kind == 0:
                    idx = _append_note_events(events, note, ctx, m.number,
                                              next_index=idx)
                else:
                    idx = _append_rest_events(events, note.start, note.duration,
                                              m.number, next_index=idx)
        else:
            cursor = m.start
            for n in notes:
                if include_rests and n.start > cursor + 1e-9:
                    idx = _append_rest_events(events, cursor, n.start - cursor,
                                              m.number, next_index=idx)
                idx = _append_note_events(events, n, ctx, m.number, next_index=idx)
                cursor = max(cursor, n.start + n.duration)
            if include_rests and m.end > cursor + 1e-9:
                idx = _append_rest_events(events, cursor, m.end - cursor,
                                          m.number, next_index=idx)

    # carry bar lines / endings from the Score measure table onto the events
    measure_map = {m.number: m for m in ms}
    last_number = ms[-1].number if ms else None
    for ev in events:
        m = measure_map.get(ev.measure)
        if m is None:
            continue
        ev.ending = m.ending
        ev.barline = "end" if (m.number == last_number and m.barline == "single") \
            else m.barline

    js = JianpuScore(title=title, composer=composer, tonic_pc=tonic_pc,
                     key_label=key_label, mode=mode, meter=meter, tempo=tempo,
                     events=events, pickup_beats=pickup_beats,
                     measure_list=ms, ref_midi=ctx.ref_midi)
    _assign_beam_groups(events, meter)
    js.warnings.extend(_validate(js))
    return js


def from_notes(notes: list[Note], tonic_pc: int, *, title: str = "",
               key_label: str = "", mode: str = "major", meter: str = "4/4",
               tempo: int = 90, include_rests: bool = True,
               tonic_ref_midi: int | None = None) -> JianpuScore:
    total = max((n.start + n.duration for n in notes if not n.is_rest), default=0.0)
    ms = build_measures(total, meter)
    return from_melody(notes, tonic_pc, title=title, key_label=key_label,
                       mode=mode, meter=meter, tempo=tempo, measures=ms,
                       tonic_ref_midi=tonic_ref_midi,
                       include_rests=include_rests)


def from_score(score: Score, voice_index: int = 0, *,
               tempo: int | None = None, include_rests: bool = True,
               tonic_ref_midi: int | None = None) -> JianpuScore:
    """Convert a Score, using the same melody source as tabs/playback."""
    from ..keys import jianpu_tonic_pc
    from ..melody import extract_melody, melody_rests

    if not score.voices:
        raise ValueError("score has no voices")
    melody, _ = extract_melody(score, voice_index, include_accompaniment=False)
    tonic = jianpu_tonic_pc(score.fifths, score.mode)
    ms = list(score.measures) or build_measures(
        max((n.start + n.duration for n in melody), default=0.0),
        score.meter, pickup_beats=score.pickup_beats)
    rests = None
    if include_rests:
        # Single rest source for the melody line (contract §2.2 / M3 item 6).
        tmp = replace(score, measures=ms)
        rests = melody_rests(tmp, melody)
    return from_melody(melody, tonic, title=score.title,
                       composer=score.composer,
                       key_label=canonical_key_name(
                           KEY_NAMES.get(score.fifths, "C")),
                       mode=score.mode, meter=score.meter,
                       tempo=score.tempo if tempo is None else tempo,
                       measures=ms, pickup_beats=score.pickup_beats,
                       tonic_ref_midi=tonic_ref_midi, rests=rests,
                       include_rests=include_rests)
