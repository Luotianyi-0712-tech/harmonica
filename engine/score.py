"""Score normalization: measures, rests, stable ids, optional quantization.

This module is the single place that turns a parser's raw note stream into the
v2 contract shape (see ``docs/v2/contracts.md`` §2). It mutates and returns the
given ``Score`` for cheapness; callers that need the original should copy first.

Time unit is the quarter note (1.0 = one quarter note), matching the rest of the
engine.
"""
from __future__ import annotations

from bisect import bisect_right

from .model import Measure, Note, Score, Voice


def parse_meter(meter: str) -> tuple[int, int]:
    try:
        num, den = meter.split("/")
        n, d = int(num), int(den)
        if n <= 0 or d <= 0:
            raise ValueError
        return n, d
    except (ValueError, AttributeError):
        return 4, 4


def beats_per_measure(meter: str) -> float:
    """Meter length in quarter-note units (6/8 -> 3.0, 3/8 -> 1.5)."""
    num, den = parse_meter(meter)
    return float(num) * 4.0 / float(den)


def build_measures(total_beats: float, meter: str,
                   pickup_beats: float = 0.0) -> list[Measure]:
    """Cover ``[0, total_beats)`` with bars; the first may be a pickup."""
    bar = beats_per_measure(meter)
    measures: list[Measure] = []
    start = 0.0
    number = 1
    if pickup_beats and pickup_beats > 0:
        first = min(float(pickup_beats), bar)
        measures.append(Measure(number=1, start=0.0, beats=first, pickup=True))
        start = first
        number = 2
    # at least one full bar, even for an empty score
    guard = 0
    while start < total_beats - 1e-9 or not measures:
        measures.append(Measure(number=number, start=start, beats=bar))
        start += bar
        number += 1
        guard += 1
        if guard > 100000:
            break
    return measures


def measure_index(measures: list[Measure], start: float) -> int:
    """Index of the measure containing ``start`` (last measure if beyond)."""
    if not measures:
        return 0
    starts = [m.start for m in measures]
    idx = bisect_right(starts, start + 1e-9) - 1
    return max(0, min(idx, len(measures) - 1))


def measure_for(score: Score, start: float) -> Measure | None:
    if not score.measures:
        return None
    return score.measures[measure_index(score.measures, start)]


def total_beats(score: Score) -> float:
    end = 0.0
    for v in score.voices:
        for n in v.notes:
            if n.is_rest:
                continue
            end = max(end, n.start + n.duration)
    for r in score.rests:
        end = max(end, r.start + r.duration)
    return end


def _ensure_measures(score: Score) -> None:
    if score.measures:
        # Normalize ordering/numbers but keep explicit barline/pickup data.
        for i, m in enumerate(score.measures):
            if not m.number:
                m.number = i + 1
        score.measures.sort(key=lambda m: m.start)
        if score.measures and score.measures[0].pickup:
            score.pickup_beats = score.measures[0].beats
        return

    end = total_beats(score)
    pickup = float(score.pickup_beats or 0.0)
    score.measures = build_measures(end, score.meter, pickup_beats=pickup)


def _assign_measures(score: Score) -> None:
    if not score.measures:
        return
    for v in score.voices:
        for n in v.notes:
            m = measure_for(score, n.start)
            if m is not None:
                n.measure = m.number
    for r in score.rests:
        m = measure_for(score, r.start)
        if m is not None:
            r.measure = m.number


def _stabilize_ids(score: Score) -> None:
    seen: set[str] = set()
    for vi, v in enumerate(score.voices):
        for i, n in enumerate(v.notes):
            if not n.id or n.id in seen:
                base = f"v{vi}n{i}"
                nid = base
                k = 1
                while nid in seen:
                    nid = f"{base}_{k}"
                    k += 1
                n.id = nid
            seen.add(n.id)
    for i, r in enumerate(score.rests):
        if not r.id or r.id in seen:
            base = f"rest{i}"
            nid = base
            k = 1
            while nid in seen:
                nid = f"{base}_{k}"
                k += 1
            r.id = nid
        seen.add(r.id)


def _quantize(score: Score, grid: float) -> None:
    if not grid or grid <= 0:
        return
    for v in score.voices:
        for n in v.notes:
            n.start = round(n.start / grid) * grid
            n.duration = max(grid, round(n.duration / grid) * grid)
            if abs(n.start) < 1e-9:
                n.start = 0.0
    score.rests = []


def fill_rests(score: Score, voice_index: int = 0) -> list[Note]:
    """Fill gaps in one voice's measures with explicit rest events.

    Rest notes are returned and stored on ``score.rests`` (not in the voice);
    ``engine.melody`` ignores them and the jianpu builder may use them.
    """
    if not score.measures:
        return []
    voice = score.voices[voice_index] if score.voices else None
    pitched = [n for n in (voice.notes if voice else []) if not n.is_rest]
    pitched.sort(key=lambda n: (n.start, n.duration))
    rests: list[Note] = []
    for m in score.measures:
        cursor = m.start
        end = m.end
        for n in pitched:
            if n.start + n.duration <= cursor + 1e-9:
                continue
            if n.start >= end - 1e-9:
                break
            if n.start > cursor + 1e-9:
                _add_rest(rests, cursor, min(n.start, end) - cursor, m.number)
            cursor = max(cursor, n.start + n.duration)
            if cursor >= end - 1e-9:
                break
        if end > cursor + 1e-9:
            _add_rest(rests, cursor, end - cursor, m.number)
    score.rests = rests
    return rests


def _add_rest(rests: list[Note], start: float, duration: float,
              measure: int) -> None:
    if duration <= 1e-6:
        return
    rests.append(Note(midi=0, start=start, duration=duration, measure=measure,
                      is_rest=True, ornament="none"))


def normalize(score: Score, *, fill_rests_enabled: bool = True,
              quantize: float | None = None,
              fill_voice: int = 0) -> Score:
    """Normalize a parsed score in place and return it.

    - ensures ``measures`` and ``Note.measure``
    - assigns stable ``Note.id``
    - optionally quantizes to a beat grid (e.g. 0.25 = 1/16)
    - optionally fills explicit rests for ``fill_voice`` into ``score.rests``
    """
    for v in score.voices:
        for n in v.notes:
            if n.duration <= 0:
                n.duration = 0.25
                score.warnings.append(f"note with non-positive duration at beat {n.start}")
            if n.start < 0:
                n.start = 0.0
    if quantize:
        _quantize(score, float(quantize))
    _ensure_measures(score)
    _assign_measures(score)
    _stabilize_ids(score)
    if fill_rests_enabled:
        fill_rests(score, fill_voice)
    return score


def copy_score(score: Score) -> Score:
    """Deep-ish copy so normalization doesn't mutate a caller's score."""
    from dataclasses import replace

    # v3: carry instrument metadata through copies -- build_result() copies
    # the score before picking a melody, so dropping program/channel here
    # would silently disable the instrument priors on every API path.
    voices = [Voice(v.name, [replace(n) for n in v.notes],
                    program=v.program, channel=v.channel, is_drum=v.is_drum)
              for v in score.voices]
    return replace(score, voices=voices,
                   measures=[replace(m) for m in score.measures],
                   rests=[replace(r) for r in score.rests],
                   warnings=list(score.warnings),
                   source=dict(score.source))
