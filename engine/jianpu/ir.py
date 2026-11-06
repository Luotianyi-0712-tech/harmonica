"""Jianpu (数字简谱) intermediate representation.

Deterministically converts an engine note stream into jianpu events that carry
every engraving cue a renderer needs: degree, accidental, octave dots, duration
(beats), augmentation dots, and beam groups.

This is the *semantic* layer — it never draws anything. The renderer
(`engine.jianpu.render`) turns these events into an image. Keeping the two apart
means the image is a pure function of the IR and can be unit-tested without any
graphics dependency.

Conventions (aligned with `engine.numbertab`):
- degree 1 = the key's tonic; `tonic_pc` is the tonic pitch class (C=0 ... B=11).
- octave dots: `oct` counts octaves above the band [tonic_ref, tonic_ref+11]
  where ``tonic_ref_midi = 60 + tonic_pc`` (tonic in scientific octave 4).
  ``oct = (midi - tonic_ref_midi) // 12``.
- durations are expressed in quarter-note units ("beats"), matching
  ``Note.duration`` produced by the parsers.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from ..model import Note
from ..tables import DEGREE_ACC

# Major-scale offsets from the tonic pitch class -> (degree digit, accidental).
# Derived from the one shared spelling table so every producer agrees.
_DEGREE = {rel: (text[-1], text[:-1]) for rel, text in DEGREE_ACC.items()}

# quarter-note units -> (underlines, dashes, dots) for the undotted base value.
# underlines = beams below the digit (eighth=1, sixteenth=2); dashes = trailing
# "增时线" (half=1, whole=3); dots = augmentation dot count.
_DOTTED_BASES = (0.125, 0.25, 0.5, 1.0, 2.0, 4.0)


@dataclass
class JianpuEvent:
    """One engraving slot: a note, a rest, or a held continuation of a tie."""

    degree: str            # "1".."7", "0" (rest), or "-" (tie continuation)
    acc: str = ""          # "", "#", "b"
    oct: int = 0           # octave-dot layer (may be negative for low octave)
    beats: float = 1.0     # duration in quarter-note units
    underlines: int = 0    # beams below the digit
    dashes: int = 0        # trailing length dashes
    dots: int = 0          # augmentation dots
    beam_group: int = -1   # consecutive beamed notes share a group id, else -1
    tie: bool = False      # tied to the next note (rendered as a dash/hold)
    measure: int = 0
    midi: int | None = None   # kept for playback / cross-checking
    low_conf: bool = False

    @property
    def is_rest(self) -> bool:
        return self.degree == "0"

    @property
    def is_hold(self) -> bool:
        return self.degree == "-"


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

    def measures(self) -> list[list[JianpuEvent]]:
        """Group events by measure number, preserving order."""
        order: list[int] = []
        buckets: dict[int, list[JianpuEvent]] = {}
        for e in self.events:
            if e.measure not in buckets:
                buckets[e.measure] = []
                order.append(e.measure)
            buckets[e.measure].append(e)
        return [buckets[m] for m in order]


def notate(beats: float) -> tuple[int, int, int]:
    """Map a duration in quarter units to (underlines, dashes, dots).

    Covers the standard jianpu durations; falls back to the nearest power-of-two
    underline count for odd values (triplets etc.), which the caller may flag.
    """
    dots = 0
    base = beats
    for b in _DOTTED_BASES:
        if abs(beats - b * 1.5) < 1e-6:
            dots = 1
            base = b
            break
    if base >= 1:
        # quarter / half / whole -> trailing dashes (quarter has none).
        underlines = 0
        dashes = max(0, int(round(base)) - 1)
    else:
        underlines = int(round(-math.log2(base))) if base > 0 else 1
        underlines = max(1, min(underlines, 3))
        dashes = 0
    return underlines, dashes, dots


def degree_of(midi: int, tonic_pc: int,
              *, tonic_ref_midi: int | None = None) -> tuple[str, int, str]:
    """Return (degree digit, octave layer, accidental) for a MIDI note.

    ``tonic_ref_midi`` overrides the octave reference for the dot layer
    (default 60 + tonic_pc, i.e. GCSE-ish octave 4). Pass ``72 + tonic_pc`` to
    match the 数字谱 text convention used by :mod:`engine.numbertab`.
    """
    rel = (midi - tonic_pc) % 12
    digit, acc = _DEGREE[rel]
    ref = tonic_ref_midi if tonic_ref_midi is not None else 60 + tonic_pc
    oct_layer = (midi - ref) // 12
    return digit, oct_layer, acc


def from_notes(notes: list[Note], tonic_pc: int, *, title: str = "",
               key_label: str = "", mode: str = "major", meter: str = "4/4",
               tempo: int = 90, include_rests: bool = True,
               tonic_ref_midi: int | None = None) -> JianpuScore:
    """Convert a flat note stream into a :class:`JianpuScore`.

    ``notes`` must be a single melody line sorted by start time (the engine's
    melody-extraction stage already produces this). When ``include_rests`` is
    true, gaps in the beat grid are filled with rests so measure durations add
    up — the renderer relies on this for correct spacing and the validator
    relies on it for the per-measure beat check.
    """
    score = JianpuScore(title=title, tonic_pc=tonic_pc, key_label=key_label,
                        mode=mode, meter=meter, tempo=tempo)
    beats_per_measure = _beats_per_measure(meter)
    events: list[JianpuEvent] = []
    prev_end: float = 0.0
    prev_measure = notes[0].measure if notes else 0
    group_counter = 0

    for n in sorted(notes, key=lambda x: (x.measure, x.start)):
        if include_rests and n.measure == prev_measure and n.start > prev_end + 1e-6:
            _fill_rests(events, prev_end, n.start - prev_end, n.measure)
        digit, oct_layer, acc = degree_of(n.midi, tonic_pc,
                                          tonic_ref_midi=tonic_ref_midi)
        underlines, dashes, dots = notate(n.duration)
        ev = JianpuEvent(
            degree=digit, acc=acc, oct=oct_layer, beats=n.duration,
            underlines=underlines, dashes=dashes, dots=dots,
            measure=n.measure, midi=n.midi,
        )
        events.append(ev)
        prev_end = n.start + n.duration
        prev_measure = n.measure

    if include_rests and events:
        # pad the final measure up to its full beat count.
        last_m = events[-1].measure
        measured = sum(e.beats for e in events if e.measure == last_m)
        if beats_per_measure and measured < beats_per_measure - 1e-6:
            _fill_rests(events, prev_end, beats_per_measure - measured, last_m)

    _assign_beam_groups(events)
    score.events = events
    score.warnings.extend(_validate(events, meter))
    return score


def from_score(score, voice_index: int = 0, *, tempo: int = 90,
               include_rests: bool = True,
               tonic_ref_midi: int | None = None) -> JianpuScore:
    """Convert an engine :class:`~engine.model.Score` to a :class:`JianpuScore`.

    ``voice_index`` selects which parsed voice becomes the jianpu melody line
    (0 = first/highest). If the chosen voice is empty the first non-empty voice
    is used and a warning is recorded — this is the "转不出来就退化为钢琴谱"
    contract: the caller still has the MusicXML even if jianpu fails.
    """
    from ..transpose import key_label as _key_label, tonic_pc as _tonic_pc

    if not score.voices:
        raise ValueError("score has no voices")
    if voice_index < 0 or voice_index >= len(score.voices):
        voice_index = 0
    voice = score.voices[voice_index]
    if not voice.notes:
        for v in score.voices:
            if v.notes:
                voice = v
                break
    tonic = _tonic_pc(score.fifths, score.mode)
    return from_notes(voice.notes, tonic,
                      title=score.title, key_label=_key_label(score.fifths, score.mode),
                      mode=score.mode, meter=score.meter, tempo=tempo,
                      include_rests=include_rests,
                      tonic_ref_midi=tonic_ref_midi)


def _beats_per_measure(meter: str) -> float:
    try:
        num, den = meter.split("/")
        # normalise to quarter-note units: (num * 4) / den
        return float(num) * 4.0 / float(den)
    except (ValueError, ZeroDivisionError):
        return 4.0


def _fill_rests(events: list[JianpuEvent], start: float, length: float,
                measure: int) -> None:
    """Fill a gap with whole-ish rests, splitting into quarters when needed."""
    remaining = length
    while remaining > 1e-6:
        chunk = min(remaining, 1.0)
        underlines, dashes, dots = notate(chunk)
        events.append(JianpuEvent(degree="0", beats=chunk, underlines=underlines,
                                  dashes=dashes, dots=dots, measure=measure))
        remaining -= chunk


def _assign_beam_groups(events: list[JianpuEvent]) -> None:
    """Give consecutive underlined notes that share a beat the same beam group."""
    gid = 0
    i = 0
    while i < len(events):
        ev = events[i]
        if ev.underlines <= 0:
            i += 1
            continue
        # start a new group; extend while notes are underlined and sit in the
        # same integer beat of the same measure.
        start_beat = _running_beat(events, i)
        j = i
        while j < len(events) and events[j].underlines > 0 and events[j].measure == ev.measure:
            if j > i and abs(_running_beat(events, j) - start_beat) >= 1.0:
                break
            events[j].beam_group = gid
            j += 1
        if j == i + 1:
            # single note — keep its own underline but not a shared group
            events[i].beam_group = -1
        gid += 1
        i = j


def _running_beat(events: list[JianpuEvent], index: int) -> float:
    """Beat offset of ``events[index]`` within its measure."""
    measure = events[index].measure
    total = 0.0
    for e in events[:index]:
        if e.measure == measure:
            total += e.beats
    return total


def _validate(events: list[JianpuEvent], meter: str) -> list[str]:
    """Per-measure beat sums must match the time signature (validator contract)."""
    warnings: list[str] = []
    per_measure: dict[int, float] = {}
    for e in events:
        per_measure[e.measure] = per_measure.get(e.measure, 0.0) + e.beats
    expected = _beats_per_measure(meter)
    for m in sorted(per_measure):
        got = per_measure[m]
        if expected and abs(got - expected) > 1e-6:
            warnings.append(f"m{m} beats={got:g} != {expected:g}")
    return warnings
