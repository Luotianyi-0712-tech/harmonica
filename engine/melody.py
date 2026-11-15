"""Melody extraction and voice decomposition (v3).

A single melody source feeds jianpu, tabs, playback and MIDI export. The default
voice picker is deliberately not "most notes": accompaniment/chord voices often
win that metric, which was the root cause of the 230-vs-126 jianpu/tab mismatch.

v3 (P0) keeps every public entry point but replaces the scoring internals:

* instrument identity from the source file (``Voice.program/channel/is_drum``),
* a capped register prior (a glockenspiel two octaves above the tune no longer
  wins by being high),
* singability (mean note length, notes per quarter) and repeated-riff rejection,
* percussion / bass / accompaniment priors plus SATB role names,
* cross-voice doubling evidence: a line played in unison by several parts is
  almost always the melody, so unison doublings add a bounded bonus and octave
  doublings add a smaller one.

The formula, its weights and the 9-file acceptance benchmark are documented in
``research/harp-midi-melody-separation-2026-11-15.md`` (P0-2). Tests must assert
selected voices and metadata, not individual weights (see docs/v3/p0-plan.md).
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from .model import DecompositionPoint, EngineError, Note, Score, ERR_NO_VOICES
from .tables import pc_name

# ---------------------------------------------------------------------------
# Instrument knowledge (General MIDI programs + multilingual track keywords).
# Programs are advisory: real files mislabel instruments (a whole string
# quartet can carry program 44 = Contrabass), so every prior is a soft bonus.
# ---------------------------------------------------------------------------
_MALLET_PROGRAMS = frozenset({8, 9, 10, 11, 12, 13, 14, 15, 112})
_PERCUSSIVE_PROGRAMS = frozenset({8, 9, 10, 11, 12, 13, 14, 15, 112, 113, 114,
                                  115, 116, 117, 118, 119})
_BASS_PROGRAMS = frozenset({32, 33, 34, 35, 36, 37, 38, 39, 43, 58})
_VOICE_PROGRAMS = frozenset({52, 53, 54})
_GUITAR_PROGRAMS = frozenset(range(24, 32))

_MALLET_WORDS = ("mallet", "percussion", "perc", "glock", "xyloph", "vibraph",
                 "marimba", "bell", "chime", "timpani", "cymbal", "triangle",
                 "钟琴", "钢片琴", "木琴", "马林巴", "颤音琴", "打击")
_BASS_WORDS = ("bass", "tuba", "contrabass", "低音", "贝斯", "大号")
_ACCOMP_WORDS = ("accomp", "chord", "pad", "harmony", "comp", "rhythm",
                 "伴奏", "和弦", "rhodes", "sound 2", "钢琴 2")
_LEAD_WORDS = ("soprano", "lead")
_INNER_WORDS = ("alto", "tenor")

# Doubling detection: two parts are "the same line" when their collapsed
# (highest note per onset) sequences line up and stay a constant number of
# semitones apart; a constant offset that is a multiple of 12 is an octave
# doubling, offset 0 is a unison doubling.
_DOUBLING_TOL = 0.06          # quarter-note onset tolerance
_DOUBLING_MIN_NOTES = 8       # lines shorter than this are too ambiguous
_DOUBLING_LEN_RATIO = 0.15    # |n_a - n_b| / max(n_a, n_b)
_DOUBLING_MIN_ALIGN = 0.85    # fraction of onsets that must line up
_DOUBLING_MIN_CONST = 0.90    # fraction of matched pairs sharing the offset
_DOUBLING_MAX_PAIRS = 20000   # hard guard; exact length pruning normally wins


# ---------------------------------------------------------------------------
# Public scoring
# ---------------------------------------------------------------------------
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


@dataclass(frozen=True)
class _LineStats:
    """Phrase-level statistics of a voice, measured on its top line."""

    notes: int = 0          # pitched notes
    onsets: int = 0         # distinct onsets (collapsed line length)
    mono: float = 0.0       # onsets / notes
    mean: float = 0.0
    mean_dur: float = 0.0   # mean duration of the top line, quarter notes
    density: float = 0.0    # onsets per quarter note over the whole piece
    lo: int = 0
    hi: int = 0
    repeat: float = 0.0     # fraction of consecutive equal top-line pitches


@dataclass(frozen=True)
class VoiceContext:
    """Precomputed per-score context so picking is O(notes) + O(candidate pairs)."""

    span: float = 0.0
    stats: tuple[_LineStats, ...] = ()
    unison: tuple[int, ...] = ()
    octave: tuple[int, ...] = ()


def _top_line(notes: list[Note]) -> list[Note]:
    """Highest note per onset -- the same collapse ``extract_melody`` performs."""
    by_start: dict[float, Note] = {}
    for n in notes:
        if n.is_rest:
            continue
        key = round(n.start, 6)
        cur = by_start.get(key)
        if cur is None or n.midi > cur.midi:
            by_start[key] = n
    return [by_start[k] for k in sorted(by_start)]


def _span_of_notes(notes: list[Note]) -> float:
    end = 0.0
    for n in notes:
        if n.is_rest:
            continue
        end = max(end, n.start + n.duration)
    return end


def _stats(notes: list[Note], span: float, line: list[Note] | None = None) -> _LineStats:
    pitched = [n for n in notes if not n.is_rest]
    if not pitched:
        return _LineStats()
    line = line if line is not None else _top_line(pitched)
    if not line:
        return _LineStats()
    span = span if span > 1e-9 else _span_of_notes(pitched) or 1.0
    covered = sum(n.duration for n in line)
    pitches = [n.midi for n in line]
    repeats = sum(1 for a, b in zip(pitches, pitches[1:]) if a == b)
    return _LineStats(
        notes=len(pitched),
        onsets=len(line),
        mono=len(line) / len(pitched),
        mean=sum(pitches) / len(pitches),
        mean_dur=covered / len(line),
        density=len(line) / span,
        lo=min(pitches),
        hi=max(pitches),
        repeat=repeats / (len(pitches) - 1) if len(pitches) > 1 else 0.0,
    )


def _constant_offset(diffs: list[int]) -> int | None:
    """Most common offset if it covers enough pairs; ``None`` otherwise."""
    if not diffs:
        return None
    first = diffs[0]
    count = diffs.count(first)         # C-speed for the common doubling case
    if count / len(diffs) >= _DOUBLING_MIN_CONST:
        most = first
    else:
        most = max(set(diffs), key=diffs.count)
        count = diffs.count(most)
        if count / len(diffs) < _DOUBLING_MIN_CONST:
            return None
    return most if most % 12 == 0 else None


def _line_diff(a: list[Note], b: list[Note],
               keys_a: tuple[float, ...] | None = None,
               keys_b: tuple[float, ...] | None = None,
               sig_a: tuple[int, ...] | None = None,
               sig_b: tuple[int, ...] | None = None) -> int | None:
    """Constant semitone offset between two top lines, or ``None``.

    ``0`` means the two parts play the same pitch level (unison doubling); a
    multiple of 12 means octave doubling. Everything else is a different line.

    ``keys_*`` are the rounded onset grids (see :func:`_onset_keys`) and
    ``sig_*`` the interval signatures (see :func:`_interval_signature`). When two
    parts share the exact same rhythm -- the normal doubling case -- equal
    interval signatures prove the constant offset outright, which turns the
    pairwise scan into C-level tuple comparisons on 20+ voice scores.
    """
    if len(a) < _DOUBLING_MIN_NOTES or len(b) < _DOUBLING_MIN_NOTES:
        return None
    if abs(len(a) - len(b)) / max(len(a), len(b)) > _DOUBLING_LEN_RATIO:
        return None
    if keys_a is not None and keys_a == keys_b:
        if sig_a is not None and sig_b is not None:
            if sig_a != sig_b:
                return None
            diff = b[0].midi - a[0].midi
            return diff if diff % 12 == 0 else None
        return _constant_offset([y.midi - x.midi for x, y in zip(a, b)])
    small, big = (a, b) if len(a) <= len(b) else (b, a)
    buckets: dict[int, list[Note]] = {}
    for m in big:
        buckets.setdefault(round(m.start / _DOUBLING_TOL), []).append(m)
    diffs: list[int] = []
    for m in small:
        key = round(m.start / _DOUBLING_TOL)
        hit = None
        for k in (key, key - 1, key + 1):
            for cand in buckets.get(k, ()):
                if abs(cand.start - m.start) <= _DOUBLING_TOL:
                    hit = cand
                    break
            if hit is not None:
                break
        if hit is not None:
            diffs.append(hit.midi - m.midi)
    if len(diffs) / len(small) < _DOUBLING_MIN_ALIGN:
        return None
    return _constant_offset(diffs)


def _onset_keys(line: list[Note]) -> tuple[float, ...]:
    return tuple(round(n.start, 2) for n in line)


def _interval_signature(line: list[Note]) -> tuple[int, ...]:
    """Pitches relative to the first one: transposition-invariant signature."""
    if not line:
        return ()
    first = line[0].midi
    return tuple(n.midi - first for n in line)


def _candidate_pairs(lengths: list[int]) -> list[tuple[int, int]]:
    """Pairs whose line lengths are close enough to ever match.

    The length-ratio test is a *necessary* condition of ``_line_diff``, so this
    pruning never loses a true doubling -- it only avoids the quadratic scan on
    large scores (60 voices, orchestral MIDI).
    """
    items = [(n, i) for i, n in enumerate(lengths) if n >= _DOUBLING_MIN_NOTES]
    items.sort()
    pairs: list[tuple[int, int]] = []
    for a in range(len(items)):
        na, ia = items[a]
        if na <= 0:
            continue
        limit = na / (1.0 - _DOUBLING_LEN_RATIO)
        for b in range(a + 1, len(items)):
            nb, ib = items[b]
            if nb > limit:
                break
            pairs.append((ia, ib))
            if len(pairs) >= _DOUBLING_MAX_PAIRS:
                return pairs
    return pairs


def build_voice_context(score: Score) -> VoiceContext:
    """Precompute lines, phrase stats and doubling votes for a whole score."""
    pitched = [[n for n in v.notes if not n.is_rest] for v in score.voices]
    span = 0.0
    for notes in pitched:
        span = max(span, _span_of_notes(notes))
    lines = [_top_line(notes) for notes in pitched]
    keys = [_onset_keys(line) for line in lines]
    sigs = [_interval_signature(line) for line in lines]
    stats = tuple(_stats(notes, span, lines[i]) for i, notes in enumerate(pitched))
    unison = [1] * len(score.voices)
    octave = [0] * len(score.voices)
    for i, j in _candidate_pairs([len(line) for line in lines]):
        diff = _line_diff(lines[i], lines[j], keys[i], keys[j], sigs[i], sigs[j])
        if diff is None:
            continue
        if diff == 0:
            unison[i] += 1
            unison[j] += 1
        else:
            octave[i] += 1
            octave[j] += 1
    return VoiceContext(span=span, stats=stats,
                        unison=tuple(unison), octave=tuple(octave))


def _is_mallet(program: int | None, low: str) -> bool:
    if program is not None and program in _MALLET_PROGRAMS:
        return True
    return any(word in low for word in _MALLET_WORDS)


def _is_percussive(program: int | None, low: str) -> bool:
    if program is not None and program in _PERCUSSIVE_PROGRAMS:
        return True
    return any(word in low for word in _MALLET_WORDS)


def _is_bass_word(low: str) -> bool:
    return any(word in low for word in _BASS_WORDS)


def _score_from_stats(voice, st: _LineStats, unison: int, octave: int) -> float:
    if not st.notes:
        return float("-inf")
    low = (voice.name or "").lower()
    program = getattr(voice, "program", None)

    score = 2.5 * st.mono
    # Capped register prior: a line two octaves above the tune must not win by
    # height alone (concert-band glockenspiel vs flute).
    score += 0.035 * min(st.mean, 81.0)
    score += 0.15 * math.log1p(st.notes)
    # A chord bed is not the melody even when its track is named "Vocal Pad".
    if st.mono >= 0.6:
        score += _name_boost(voice.name)

    # Singability: a melody breathes, a riff does not.
    score += 0.55 * min(1.0, st.mean_dur / 1.0)
    score -= 0.40 * max(0.0, st.density - 0.8)
    score -= 1.40 * max(0.0, 0.85 - st.mono) / 0.85
    score -= 0.90 * min(1.0, max(0.0, 0.30 - st.mean_dur) / 0.30)
    if (st.hi - st.lo) < 12 and st.mean_dur < 0.30:
        score -= 0.60

    # Instrument priors (soft: real files mislabel programs).
    if _is_mallet(program, low):
        score -= 3.0
    if _is_bass_word(low) or (program is not None and program in _BASS_PROGRAMS
                              and st.mean < 50):
        score -= 1.5
    if (any(word in low for word in _ACCOMP_WORDS)
            or (program is not None and program in _GUITAR_PROGRAMS and st.repeat > 0.4)):
        score -= 1.0
    if program is not None and program in _VOICE_PROGRAMS:
        score += 0.5
    if any(word in low for word in _LEAD_WORDS):
        score += 0.6                      # SATB: the soprano is the tune
    elif any(word in low for word in _INNER_WORDS):
        score -= 0.4

    # Cross-voice doubling: a line many parts play in unison is the melody.
    score += 0.20 * (unison - 1) + 0.05 * octave
    return score


def voice_score(voice, context: VoiceContext | None = None,
                index: int | None = None) -> float:
    """Heuristic melody-ness of one voice.

    ``context``/``index`` come from :func:`build_voice_context` and enable the
    cross-voice doubling terms; without them the score is purely per-voice, so
    ``voice_score(voice)`` stays a usable standalone helper.
    """
    if context is not None and index is not None and 0 <= index < len(context.stats):
        st = context.stats[index]
        unison = context.unison[index]
        octave = context.octave[index]
    else:
        notes = [n for n in voice.notes if not n.is_rest]
        st = _stats(notes, _span_of_notes(notes))
        unison, octave = 1, 0
    return _score_from_stats(voice, st, unison, octave)


def voice_labels(voice, context: VoiceContext | None = None,
                 index: int | None = None) -> list[str]:
    """UI labels for a voice: percussion / bass / accompaniment."""
    if context is not None and index is not None and 0 <= index < len(context.stats):
        st = context.stats[index]
    else:
        notes = [n for n in voice.notes if not n.is_rest]
        st = _stats(notes, _span_of_notes(notes))
    low = (voice.name or "").lower()
    program = getattr(voice, "program", None)
    labels: list[str] = []
    if _is_percussive(program, low):
        labels.append("percussion")
    if _is_bass_word(low) or (st.notes and st.mean < 52):
        labels.append("bass")
    if (not st.notes) or st.mono < 0.6 or any(word in low for word in _ACCOMP_WORDS):
        labels.append("accompaniment")
    return labels


def voice_hints(score: Score) -> list[dict]:
    """Ranked per-voice hints for the UI/API (score descending, auto first).

    The returned ``index`` is the position in ``score.voices``; the list order is
    the recommended display order. ``auto`` marks the voice the picker would use.
    """
    ctx = build_voice_context(score)
    ranked = sorted(range(len(score.voices)),
                    key=lambda i: (-_score_from_stats(score.voices[i], ctx.stats[i],
                                                      ctx.unison[i], ctx.octave[i]), i))
    hints = []
    for rank, i in enumerate(ranked):
        voice = score.voices[i]
        st = ctx.stats[i]
        hints.append({
            "index": i,
            "name": voice.name,
            "score": round(_score_from_stats(voice, st, ctx.unison[i], ctx.octave[i]), 3),
            "mean_pitch": round(st.mean, 1),
            "mono": round(st.mono, 3),
            "program": getattr(voice, "program", None),
            "labels": voice_labels(voice, ctx, i),
            "auto": rank == 0,
        })
    return hints


def pick_melody_voice(score: Score, chosen_voice: int | None = None) -> int:
    if not score.voices:
        raise EngineError(ERR_NO_VOICES, "score contains no voices")
    if chosen_voice is not None and 0 <= chosen_voice < len(score.voices):
        return chosen_voice
    ctx = build_voice_context(score)
    return max(range(len(score.voices)),
               key=lambda i: _score_from_stats(score.voices[i], ctx.stats[i],
                                               ctx.unison[i], ctx.octave[i]))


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
