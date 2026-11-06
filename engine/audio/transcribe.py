"""Note transcription for the L1 audio→score path (M8b).

Two engines, both CPU-only and offline:

``basic-pitch`` (Spotify, Apache-2.0)
    ONNX export shipped in the wheel (``nmp.onnx``, 230 KB).  It predicts
    onsets, frames and note activations jointly and returns note events with an
    amplitude we use as a heuristic confidence.  Python 3.12 cannot resolve its
    dependency set (``tensorflow<2.15.1`` has no 3.12 wheel), so install it with
    ``pip install --no-deps basic-pitch==0.4.0``.

``librosa.pyin``
    Model-free F0 tracker used as the fallback (and for the octave cross-check).
    Warm inference is ~0.6 s for 8 s of audio on the i3-2350M, but the first call
    pays numba JIT (~2.5 s) — :func:`warmup` avoids that on the first request.

The post-processing in :func:`postprocess` is pure Python/numpy and is where the
L1 rules live: drop blips <40 ms, glue re-articulations <50 ms apart, collapse
each onset to its most confident note (harmonica is monophonic) and flag
``polyphonic_suspected`` instead of silently pretending the input was clean.
"""
from __future__ import annotations

import contextlib
import io
import os
import tempfile
import threading
from dataclasses import dataclass, field

import numpy as np

from .decode import AudioError, SAMPLE_RATE

MIN_NOTE_SECONDS = 0.04        # <40 ms blips are model noise, not notes
MERGE_GAP_SECONDS = 0.05       # re-articulation of the same pitch
ONSET_TOLERANCE_SECONDS = 0.03  # notes starting this close share an onset
MIN_MIDI = 36                  # C2 — below this basic-pitch guesses garbage
MAX_MIDI = 96                  # C7 — harmonica range ceiling
POLYPHONIC_OVERLAP_RATIO = 0.20

_MODEL = None
_MODEL_LOCK = threading.Lock()


@dataclass
class NoteEvent:
    """A transcribed note in seconds (before quantization)."""

    start: float
    end: float
    midi: int
    confidence: float = 1.0

    @property
    def duration(self) -> float:
        return max(0.0, self.end - self.start)

    def as_tuple(self) -> tuple[float, float, int, float]:
        return (self.start, self.end, self.midi, self.confidence)


@dataclass
class Transcription:
    notes: list[NoteEvent]
    engine: str = ""
    polyphonic_suspected: bool = False
    overlap_ratio: float = 0.0
    collapsed: int = 0
    warnings: list[str] = field(default_factory=list)


def _midi_from_hz(hz: float) -> int:
    return int(round(69 + 12 * np.log2(hz / 440.0)))


# --------------------------------------------------------------------------
# engines
# --------------------------------------------------------------------------

def basic_pitch_available() -> bool:
    try:
        import basic_pitch.inference  # noqa: F401

        return True
    except Exception:
        return False


def pyin_available() -> bool:
    try:
        import librosa  # noqa: F401

        return True
    except Exception:
        return False


def available_engines() -> list[str]:
    out = []
    if basic_pitch_available():
        out.append("basic-pitch")
    if pyin_available():
        out.append("pyin")
    return out


def _load_basic_pitch_model():
    global _MODEL
    with _MODEL_LOCK:
        if _MODEL is None:
            from basic_pitch import ICASSP_2022_MODEL_PATH
            from basic_pitch.inference import Model

            _MODEL = Model(ICASSP_2022_MODEL_PATH)
        return _MODEL


def _basic_pitch_raw(y: np.ndarray, sr: int, *,
                     onset_threshold: float = 0.5,
                     frame_threshold: float = 0.3) -> list[tuple[float, float, int, float]]:
    import soundfile as sf
    from basic_pitch.inference import predict

    model = _load_basic_pitch_model()
    fd, path = tempfile.mkstemp(prefix="harp-audio-", suffix=".wav")
    os.close(fd)
    try:
        sf.write(path, np.asarray(y, dtype=np.float32), int(sr))
        # basic-pitch prints progress to stdout; keep the server log clean
        with contextlib.redirect_stdout(io.StringIO()):
            _model_output, _midi, note_events = predict(
                path, model,
                onset_threshold=float(onset_threshold),
                frame_threshold=float(frame_threshold),
                minimum_note_length=MIN_NOTE_SECONDS * 1000.0,
                minimum_frequency=librosa_hz(MIN_MIDI),
                maximum_frequency=librosa_hz(MAX_MIDI),
            )
    finally:
        with contextlib.suppress(OSError):
            os.unlink(path)

    raw = []
    for ev in note_events:
        start, end, pitch, amplitude = ev[0], ev[1], ev[2], ev[3]
        raw.append((float(start), float(end), int(pitch), float(amplitude)))
    return raw


def librosa_hz(midi: int) -> float:
    return float(440.0 * 2.0 ** ((int(midi) - 69) / 12.0))


def _pyin_raw(y: np.ndarray, sr: int, *,
              fmin_midi: int = MIN_MIDI,
              fmax_midi: int = MAX_MIDI) -> list[tuple[float, float, int, float]]:
    import librosa

    f0, voiced_flag, voiced_prob = librosa.pyin(
        y, fmin=librosa_hz(fmin_midi), fmax=librosa_hz(fmax_midi), sr=sr,
        frame_length=2048, hop_length=256, center=True)
    times = librosa.times_like(f0, sr=sr, hop_length=256)
    frame_dt = 256.0 / float(sr)

    raw: list[tuple[float, float, int, float]] = []
    seg_start = None
    seg_midi = 0
    probs: list[float] = []
    last_t = 0.0
    for t, hz, voiced, prob in zip(times, f0, voiced_flag, voiced_prob):
        last_t = float(t)
        ok = bool(voiced) and np.isfinite(hz) and hz > 0
        midi = _midi_from_hz(float(hz)) if ok else -1
        if ok and seg_start is not None and midi == seg_midi:
            probs.append(float(prob))
            continue
        if seg_start is not None:
            raw.append((seg_start, float(t), seg_midi,
                        float(np.mean(probs)) if probs else 0.5))
        if ok:
            seg_start = float(t)
            seg_midi = midi
            probs = [float(prob)]
        else:
            seg_start = None
            probs = []
    if seg_start is not None:
        raw.append((seg_start, last_t + frame_dt, seg_midi,
                    float(np.mean(probs)) if probs else 0.5))
    return raw


# --------------------------------------------------------------------------
# post-processing (pure, unit-tested)
# --------------------------------------------------------------------------

def _union_length(intervals: list[tuple[float, float]]) -> float:
    if not intervals:
        return 0.0
    spans = sorted(intervals)
    total = 0.0
    cur_s, cur_e = spans[0]
    for s, e in spans[1:]:
        if s <= cur_e:
            cur_e = max(cur_e, e)
        else:
            total += cur_e - cur_s
            cur_s, cur_e = s, e
    total += cur_e - cur_s
    return max(0.0, total)


def postprocess(raw: list[tuple[float, float, int, float]], *,
                min_duration: float = MIN_NOTE_SECONDS,
                merge_gap: float = MERGE_GAP_SECONDS,
                onset_tolerance: float = ONSET_TOLERANCE_SECONDS,
                min_midi: int = MIN_MIDI, max_midi: int = MAX_MIDI) -> Transcription:
    """Turn raw ``(start, end, midi, confidence)`` events into clean L1 notes."""
    events = []
    for start, end, midi, conf in raw:
        start = max(0.0, float(start))
        end = float(end)
        if end <= start:
            continue
        if not (min_midi <= int(midi) <= max_midi):
            continue
        if (end - start) < min_duration:
            continue
        events.append([start, end, int(midi), float(np.clip(conf, 0.0, 1.0))])
    events.sort(key=lambda e: (e[0], e[1], e[2]))

    # 1) glue re-articulations of the same pitch
    merged: list[list[float]] = []
    for ev in events:
        if merged:
            prev = merged[-1]
            if ev[2] == prev[2] and (ev[0] - prev[1]) < merge_gap:
                prev[1] = max(prev[1], ev[1])
                prev[3] = max(prev[3], ev[3])
                continue
        merged.append(ev)

    # 2) polyphony measurements on the (still polyphonic) note stream
    total = sum(e[1] - e[0] for e in merged)
    overlap = total - _union_length([(e[0], e[1]) for e in merged])
    overlap_ratio = float(overlap / total) if total > 0 else 0.0

    # 3) onset grouping: harmonica is monophonic → keep the most confident note
    groups: list[list[list[float]]] = []
    for ev in merged:
        if groups and (ev[0] - groups[-1][0][0]) <= onset_tolerance:
            groups[-1].append(ev)
        else:
            groups.append([ev])
    collapsed = 0
    notes: list[NoteEvent] = []
    for group in groups:
        if len(group) > 1:
            collapsed += len(group) - 1
            group.sort(key=lambda e: (e[3], e[2]), reverse=True)
        start, end, midi, conf = group[0]
        notes.append(NoteEvent(start=start, end=end, midi=int(midi),
                               confidence=float(conf)))

    notes.sort(key=lambda n: n.start)
    suspected = collapsed > 0 or overlap_ratio >= POLYPHONIC_OVERLAP_RATIO
    warnings: list[str] = []
    if suspected:
        warnings.append(
            "疑似多声部：检测到同时发声，已按 onset 保留置信度最高的音"
            f"（折叠 {collapsed} 个重叠音）；如需完整和弦谱请改用谱面输入")
    return Transcription(notes=notes, polyphonic_suspected=suspected,
                         overlap_ratio=overlap_ratio, collapsed=collapsed,
                         warnings=warnings)


# --------------------------------------------------------------------------
# public API
# --------------------------------------------------------------------------

def transcribe(y: np.ndarray, sr: int = SAMPLE_RATE, *, engine: str = "auto",
               onset_threshold: float = 0.5,
               frame_threshold: float = 0.3) -> Transcription:
    """Transcribe mono audio into note events (seconds).

    ``engine`` is ``auto`` (basic-pitch, fall back to pyin), ``basic-pitch`` or
    ``pyin``.  Raises :class:`AudioError` ``ERR_NO_NOTES`` when nothing is found
    and ``ERR_AUDIO_DECODE`` when no engine is installed.
    """
    y = np.asarray(y, dtype=np.float32).reshape(-1)
    if y.size == 0:
        raise AudioError("ERR_NO_NOTES", "音频为空，没有可识别的音符", status=422,
                         detail="empty samples", stage="transcribe")
    wanted = (engine or "auto").lower()
    engines: list[tuple[str, object]] = []
    if wanted in ("auto", "basic-pitch", "basic_pitch"):
        if basic_pitch_available():
            engines.append(("basic-pitch", _basic_pitch_raw))
        elif wanted != "auto":
            raise AudioError(
                "ERR_AUDIO_DECODE", "basic-pitch 未安装",
                detail="pip install --no-deps basic-pitch==0.4.0", stage="transcribe")
    if wanted in ("auto", "pyin") and pyin_available():
        engines.append(("pyin", _pyin_raw))
    if not engines:
        raise AudioError(
            "ERR_AUDIO_DECODE", "音频转录引擎未安装（需要 basic-pitch 或 librosa）",
            status=503, detail="no engine available", stage="transcribe")

    last_exc: Exception | None = None
    for name, fn in engines:
        try:
            if name == "basic-pitch":
                raw = fn(y, sr, onset_threshold=onset_threshold,
                         frame_threshold=frame_threshold)  # type: ignore[operator]
            else:
                raw = fn(y, sr)  # type: ignore[operator]
        except AudioError:
            raise
        except Exception as exc:  # engine crashed → try the next one
            last_exc = exc
            continue
        result = postprocess(raw)
        result.engine = name
        if result.notes:
            return result
        last_exc = AudioError("ERR_NO_NOTES", "没有识别到音符", detail="no note events")

    if isinstance(last_exc, AudioError):
        raise last_exc
    raise AudioError("ERR_NO_NOTES",
                     "没有识别到音符，请确认录音是单声部旋律且音量足够",
                     status=422, detail=str(last_exc)[:300] if last_exc else "",
                     stage="transcribe")


def warmup() -> None:
    """Pay numba/model warm-up cost at startup instead of the first request."""
    y = np.zeros(int(SAMPLE_RATE * 0.5), dtype=np.float32)
    with contextlib.suppress(Exception):
        if basic_pitch_available():
            _load_basic_pitch_model()
    with contextlib.suppress(Exception):
        if pyin_available():
            import librosa

            librosa.pyin(y + 0.01, fmin=librosa_hz(MIN_MIDI),
                         fmax=librosa_hz(MAX_MIDI), sr=SAMPLE_RATE,
                         frame_length=2048)
