"""Melody extraction and voice decomposition (v2).

A single melody source feeds jianpu, tabs, playback and MIDI export. The default
voice picker is deliberately not "most notes": accompaniment/chord voices often
win that metric, which was the root cause of the 230-vs-126 jianpu/tab mismatch.
"""
from __future__ import annotations

import math

from .model import DecompositionPoint, EngineError, Note, Score, ERR_NO_VOICES
from .tables import pc_name


def _mean_pitch(notes: list[Note]) -> float:
    pitched = [n for n in notes if not n.is_rest]
    if not pitched:
        return 0.0
    return sum(n.midi for n in pitched) / len(pitched)


def _name_boost(name: str) -> float:
    low = (name or "").lower()
    boost = 0.0
    for word in ("melody", "vocal", "voice", "lead", "solo", "主旋律", "旋律", "人声"):
        if word in low:
            boost += 2.5
            break
    for word in ("bass", "accomp", "chord", "harmony", "伴奏", "和弦", "低音"):
        if word in low:
            boost -= 2.0
            break
    if "track" in low:
        boost += 0.0
    return boost


def voice_score(voice) -> float:
    """Heuristic: prefer monophonic, high, named melody voices over chord beds."""
    pitched = [n for n in voice.notes if not n.is_rest]
    if not pitched:
        return float("-inf")
    starts = {round(n.start, 6) for n in pitched}
    distinct = len(starts)
    overlap = max(0, len(pitched) - distinct)
    mono = distinct / len(pitched)
    mean = _mean_pitch(pitched)
    score = (_name_boost(voice.name)
             + 2.5 * mono
             + 0.035 * mean
             + 0.15 * math.log1p(len(pitched))
             - 0.03 * overlap)
    # Piano/bass accompaniment often has more notes but sits far below the
    # melody. Without a track-name hint, prefer the upper register.
    if mean < 55 and "bass" not in (voice.name or "").lower():
        score -= 2.5
    return score


def pick_melody_voice(score: Score, chosen_voice: int | None = None) -> int:
    if not score.voices:
        raise EngineError(ERR_NO_VOICES, "score contains no voices")
    if chosen_voice is not None and 0 <= chosen_voice < len(score.voices):
        return chosen_voice
    best = max(range(len(score.voices)),
               key=lambda i: voice_score(score.voices[i]))
    return best


def extract_melody(score: Score, chosen_voice: int | None = None,
                   include_accompaniment: bool = False,
                   strategy: str = "top") -> tuple[list[Note], list[DecompositionPoint]]:
    """Pick the melody line and decompose everything else.

    ``strategy`` controls chord collapse for notes sharing an onset:
    ``top`` (default, highest), ``lowest``, or ``root`` (lowest pitch class,
    falling back to top).
    """
    if not score.voices:
        raise EngineError(ERR_NO_VOICES, "score contains no voices")
    chosen = pick_melody_voice(score, chosen_voice)
    decomps: list[DecompositionPoint] = []
    melody: list[Note] = []

    by_start: dict[float, list[Note]] = {}
    for n in score.voices[chosen].notes:
        if n.is_rest:
            continue
        if n.ornament != "none":
            decomps.append(DecompositionPoint("ornament_dropped", n.measure,
                                              f"note {n.midi}"))
            continue
        by_start.setdefault(round(n.start, 6), []).append(n)

    for start in sorted(by_start):
        group = by_start[start]
        if len(group) > 1:
            if strategy == "lowest":
                keep = min(group, key=lambda n: n.midi)
            elif strategy == "root":
                keep = min(group, key=lambda n: (n.midi % 12, n.midi))
            else:
                keep = max(group, key=lambda n: n.midi)
            for n in group:
                if n is not keep:
                    decomps.append(DecompositionPoint(
                        "chord_collapsed", n.measure,
                        f"notes at beat {n.start} (kept {keep.midi})"))
        else:
            keep = group[0]
        keep.is_melody = True
        melody.append(keep)

    melody.sort(key=lambda x: (x.start, x.midi))

    for vi, voice in enumerate(score.voices):
        if vi == chosen:
            continue
        pitched = [n for n in voice.notes if not n.is_rest]
        if not pitched:
            continue
        if _mean_pitch(pitched) < 48:
            for n in pitched:
                decomps.append(DecompositionPoint(
                    "low_voice_dropped", n.measure, f"voice {vi} mean below C3"))
        elif not include_accompaniment:
            for n in pitched:
                decomps.append(DecompositionPoint(
                    "accompaniment_skipped", n.measure, f"voice {vi}"))
        else:
            melody.extend(pitched)

    if include_accompaniment:
        melody.sort(key=lambda x: (x.start, x.midi))
    return melody, decomps


def melody_rests(score: Score, melody: list[Note]) -> list[Note]:
    """Rest events for the melody line, measure by measure.

    Uses the score's measure table and the melody's occupied intervals. This is
    the rest source for jianpu (the score-level ``rests`` are only a fallback).
    """
    from .score import measure_for

    if not score.measures:
        return []
    rests: list[Note] = []
    occupied = sorted((n.start, n.start + n.duration) for n in melody)
    for m in score.measures:
        cursor = m.start
        end = m.end
        for start, stop in occupied:
            if stop <= cursor + 1e-9:
                continue
            if start >= end - 1e-9:
                break
            if start > cursor + 1e-9:
                rests.append(Note(midi=0, start=cursor, duration=start - cursor,
                                  measure=m.number, is_rest=True))
            cursor = max(cursor, stop)
            if cursor >= end - 1e-9:
                break
        if end > cursor + 1e-9:
            rests.append(Note(midi=0, start=cursor, duration=end - cursor,
                              measure=m.number, is_rest=True))
    return rests


def chord_labels(score: Score, melody: list[Note],
                 tolerance: float = 0.05) -> list[tuple[float, str]]:
    """Chord labels from simultaneous pitches at melody-note starts."""
    allnotes = [n for v in score.voices for n in v.notes if not n.is_rest]
    out: list[tuple[float, str]] = []
    for n in melody:
        if n.is_rest:
            continue
        sim = [m for m in allnotes if abs(m.start - n.start) < tolerance]
        if len(sim) >= 2:
            lowest = min(m.midi for m in sim)
            out.append((n.start, pc_name(lowest)))
    return out
