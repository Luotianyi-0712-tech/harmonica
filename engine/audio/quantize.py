"""Beat tracking and quantization (M8c).

Audio gives note onsets in seconds; the engine speaks quarter-note units
(``contracts.md`` §2: 1.0 = one quarter note).  This module bridges the two:

* :func:`estimate_beat` asks librosa for a tempo/beat grid, with a sanity check
  that rejects absurd tempos instead of silently quantizing a hum to 37 BPM;
* :func:`snap_events` snaps onsets and durations to a 1/16 grid (with an optional
  1/12 triplet candidate), enforces monophony and emits human warnings;
* :func:`build_score` produces a v2 :class:`~engine.model.Score` and runs
  ``engine.score.normalize`` so measures/ids/rests exist before the shared
  pipeline touches it.

Nothing here guesses song structure (no verse/chorus splitting — see M8 §4.5);
a wrong BPM is exposed to the user instead of being hidden.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from ..model import Note, Score, Voice
from ..score import normalize

GRIDS: dict[str, float] = {
    "1/16": 0.25,
    "1/8": 0.5,
    "1/4": 1.0,
    "triplet": 1.0 / 3.0,
    "1/12": 1.0 / 3.0,
}
DEFAULT_GRID = "1/16"
DEFAULT_BPM = 90.0
TRIPLET_BIAS = 0.6          # only prefer a triplet when clearly closer
MIN_BPM, MAX_BPM = 50.0, 200.0


@dataclass
class BeatInfo:
    bpm: float = DEFAULT_BPM
    beats: list[float] = field(default_factory=list)
    confidence: float = 0.0
    source: str = "default"        # librosa|user|default
    warnings: list[str] = field(default_factory=list)


@dataclass
class SnappedNote:
    midi: int
    start: float          # quarter notes
    duration: float       # quarter notes
    confidence: float = 1.0
    tuplet: tuple[int, int] | None = None


def parse_grid(grid: str | float | None) -> float:
    """``"1/16"``/``"triplet"``/``0.25`` → grid length in quarter notes."""
    if grid is None or grid == "":
        return GRIDS[DEFAULT_GRID]
    if isinstance(grid, (int, float)):
        val = float(grid)
    else:
        key = str(grid).strip().lower()
        if key in GRIDS:
            return GRIDS[key]
        try:
            val = float(key)
        except ValueError:
            return GRIDS[DEFAULT_GRID]
    return val if val > 0 else GRIDS[DEFAULT_GRID]


def _tempo_confidence(beats: list[float]) -> float:
    if len(beats) < 4:
        return 0.2
    iois = np.diff(np.asarray(beats, dtype=np.float64))
    iois = iois[iois > 0]
    if iois.size < 2:
        return 0.2
    cv = float(np.std(iois) / max(1e-9, np.mean(iois)))
    return float(np.clip(1.0 - cv * 2.0, 0.0, 1.0))


def estimate_beat(y: np.ndarray, sr: int, *, min_bpm: float = MIN_BPM,
                  max_bpm: float = MAX_BPM) -> BeatInfo:
    """Estimate tempo and beat times (seconds) from mono audio."""
    y = np.asarray(y, dtype=np.float32).reshape(-1)
    if y.size == 0:
        return BeatInfo(warnings=["音频为空，已按默认 90 BPM 处理"])
    try:
        import librosa
    except Exception:
        return BeatInfo(confidence=0.0, source="default",
                        warnings=["节拍检测组件不可用，已按默认 90 BPM 处理，可手动改 BPM"])
    try:
        tempo, beats = librosa.beat.beat_track(y=y, sr=sr, units="time")
    except Exception as exc:  # pragma: no cover - librosa is a hard dep
        return BeatInfo(confidence=0.0, source="default",
                        warnings=[f"节拍检测失败（{type(exc).__name__}），已按默认 90 BPM 处理"])
    bpm = float(np.atleast_1d(tempo)[0]) if np.size(tempo) else DEFAULT_BPM
    beat_times = [float(b) for b in np.atleast_1d(beats)]
    warnings: list[str] = []
    if not (min_bpm <= bpm <= max_bpm):
        warnings.append(f"节拍估计异常（{bpm:.0f} BPM），已按默认 90 BPM 处理，可手动改 BPM")
        return BeatInfo(confidence=0.0, source="default", warnings=warnings)
    conf = _tempo_confidence(beat_times)
    if conf < 0.35:
        warnings.append(
            f"节拍不稳定（{bpm:.0f} BPM，置信度 {conf:.2f}），时值可能不准，可手动改 BPM 或网格")
    return BeatInfo(bpm=bpm, beats=beat_times, confidence=conf,
                    source="librosa", warnings=warnings)


def bpm_from_onsets(notes, *, min_bpm: float = 60.0, max_bpm: float = 180.0,
                    default_bpm: float = DEFAULT_BPM) -> tuple[float, float]:
    """Fallback tempo from inter-onset intervals (humming has no drum track).

    librosa's beat tracker needs periodic energy peaks; a legato hum often has
    none.  The median inter-onset interval is a decent proxy for the fastest
    common note value — fold it into a singable range and expose the guess.
    Returns ``(bpm, confidence)``.
    """
    starts = sorted(float(n.start) for n in notes)
    if len(starts) < 4:
        return default_bpm, 0.0
    iois = np.diff(np.asarray(starts, dtype=np.float64))
    iois = iois[(iois > 0.08) & (iois < 2.5)]
    if iois.size < 3:
        return default_bpm, 0.0
    # 25th percentile, not the median: merged notes double some IOIs and would
    # otherwise drag the tempo below the real beat.
    base = float(np.percentile(iois, 25))
    if base <= 0:
        return default_bpm, 0.0
    bpm = 60.0 / base
    while bpm < min_bpm:
        bpm *= 2.0
    while bpm > max_bpm:
        bpm /= 2.0
    if not (min_bpm <= bpm <= max_bpm):
        return default_bpm, 0.0
    share = float(np.mean(np.abs(iois - base) <= 0.2 * base))
    if share < 0.3:
        return default_bpm, 0.0
    conf = float(np.clip(0.3 + 0.5 * share, 0.0, 0.6))
    return float(bpm), conf


def _snap(value: float, grid: float, triplet: float | None) -> tuple[float, bool]:
    base = round(value / grid) * grid
    if triplet is None:
        return base, False
    tri = round(value / triplet) * triplet
    if abs(tri - value) < abs(base - value) * TRIPLET_BIAS:
        return tri, True
    return base, False


def snap_events(notes, *, bpm: float, grid: str | float = DEFAULT_GRID,
                allow_triplet: bool = True, meter: str = "4/4",
                min_duration: float | None = None) -> tuple[list[SnappedNote], list[str]]:
    """Snap note events (seconds) onto a beat grid and return quarter-note notes."""
    grid_beats = parse_grid(grid)
    triplet = (1.0 / 3.0) if allow_triplet and abs(grid_beats - 1.0 / 3.0) > 1e-9 else None
    if abs(grid_beats - 1.0 / 3.0) < 1e-9:
        triplet = None  # the main grid already is the triplet grid
    bpm = float(bpm) if bpm and bpm > 0 else DEFAULT_BPM
    scale = bpm / 60.0

    warnings: list[str] = []
    snapped: list[SnappedNote] = []
    for ev in notes:
        start_s = ev.start if hasattr(ev, "start") else ev[0]
        end_s = ev.end if hasattr(ev, "end") else ev[1]
        midi = int(ev.midi if hasattr(ev, "midi") else ev[2])
        conf = float(getattr(ev, "confidence", 1.0))
        start_b, is_trip = _snap(max(0.0, start_s) * scale, grid_beats, triplet)
        dur_b, dur_trip = _snap(max(grid_beats, (end_s - start_s) * scale),
                                grid_beats, triplet)
        unit = (1.0 / 3.0) if (is_trip or dur_trip) else grid_beats
        dur_b = max(unit, dur_b)
        snapped.append(SnappedNote(midi=midi, start=round(start_b, 6),
                                   duration=round(dur_b, 6), confidence=conf,
                                   tuplet=(3, 2) if (is_trip or dur_trip) else None))

    snapped.sort(key=lambda n: (n.start, n.midi))

    # monophonic cleanup: same snapped onset → keep the most confident note
    deduped: list[SnappedNote] = []
    dropped = 0
    for n in snapped:
        if deduped and abs(n.start - deduped[-1].start) < 1e-6:
            dropped += 1
            if n.confidence > deduped[-1].confidence:
                deduped[-1] = n
            continue
        deduped.append(n)
    if dropped:
        warnings.append(f"{dropped} 个音量化到同一拍点，已保留置信度最高的一个")

    # no overlaps: a note may not ring past the next onset
    trimmed = 0
    for i, n in enumerate(deduped[:-1]):
        nxt = deduped[i + 1]
        max_len = nxt.start - n.start
        if n.duration > max_len + 1e-9:
            n.duration = max(grid_beats, round(max_len / grid_beats) * grid_beats)
            trimmed += 1
    if trimmed:
        warnings.append(f"{trimmed} 个音的时值被下一音起点截断（单声部约束）")

    if not deduped:
        return [], warnings
    return deduped, warnings


def build_score(notes: list[SnappedNote], *, bpm: float, meter: str = "4/4",
                fifths: int = 0, mode: str = "major", title: str = "Audio",
                source: dict | None = None,
                warnings: list[str] | None = None,
                key_explicit: bool = False,
                time_explicit: bool = False,
                pickup_beats: float = 0.0) -> Score:
    """Assemble a normalized v2 :class:`Score` from quantized notes."""
    engine_notes = [
        Note(midi=int(n.midi), start=float(n.start), duration=float(n.duration),
             confidence=float(n.confidence), tuplet=n.tuplet)
        for n in notes
    ]
    score = Score(
        title=title or "Audio",
        fifths=int(fifths),
        mode=mode if mode in ("major", "minor") else "major",
        meter=meter or "4/4",
        tempo=max(1, int(round(bpm))),
        pickup_beats=float(pickup_beats or 0.0),
        voices=[Voice(name="melody", notes=engine_notes)],
        warnings=list(warnings or []),
        source=dict(source or {"kind": "audio"}),
    )
    score.key_explicit = bool(key_explicit)
    score.time_explicit = bool(time_explicit)
    normalize(score, fill_rests_enabled=True, quantize=None)
    return score
