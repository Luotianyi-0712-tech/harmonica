"""Melody extraction and voice decomposition."""
from __future__ import annotations

from .model import DecompositionPoint, EngineError, Note, Score, ERR_NO_VOICES
from .tables import pc_name


def _mean_pitch(notes: list[Note]) -> float:
    if not notes:
        return 0.0
    return sum(n.midi for n in notes) / len(notes)


def extract_melody(score: Score, chosen_voice: int | None = None,
                   include_accompaniment: bool = False) -> tuple[list[Note], list[DecompositionPoint]]:
    """Pick the melody line (default: highest-pitch voice) and decompose the rest."""
    if not score.voices:
        raise EngineError(ERR_NO_VOICES, "score contains no voices")
    if chosen_voice is None:
        chosen = max(range(len(score.voices)), key=lambda vi: _mean_pitch(score.voices[vi].notes))
    else:
        chosen = chosen_voice

    decomps: list[DecompositionPoint] = []
    melody: list[Note] = []
    seen: dict[float, Note] = {}
    for n in score.voices[chosen].notes:
        if n.ornament != "none":
            decomps.append(DecompositionPoint("ornament_dropped", n.measure, f"note {n.midi}"))
            continue
        prev = seen.get(n.start)
        if prev is not None:
            if n.midi > prev.midi:
                melody.remove(prev)
                melody.append(n)
                seen[n.start] = n
            decomps.append(DecompositionPoint("chord_collapsed", n.measure,
                                              f"notes at beat {n.start}"))
            continue
        seen[n.start] = n
        melody.append(n)
    melody.sort(key=lambda x: (x.start, x.midi))

    for vi, voice in enumerate(score.voices):
        if vi == chosen or not voice.notes:
            continue
        if _mean_pitch(voice.notes) < 48:
            for n in voice.notes:
                decomps.append(DecompositionPoint("low_voice_dropped", n.measure,
                                                  f"voice {vi} mean below C3"))
        elif not include_accompaniment:
            for n in voice.notes:
                decomps.append(DecompositionPoint("accompaniment_skipped", n.measure,
                                                  f"voice {vi}"))
        else:
            melody.extend(voice.notes)
    if include_accompaniment:
        melody.sort(key=lambda x: (x.start, x.midi))
    return melody, decomps


def chord_labels(score: Score, melody: list[Note], tolerance: float = 0.05) -> list[tuple[float, str]]:
    """Chord labels from simultaneous pitches at melody-note starts (lowest pc name)."""
    allnotes = [n for v in score.voices for n in v.notes]
    out: list[tuple[float, str]] = []
    for n in melody:
        sim = [m for m in allnotes if abs(m.start - n.start) < tolerance]
        if len(sim) >= 2:
            lowest = min(m.midi for m in sim)
            out.append((n.start, pc_name(lowest)))
    return out
