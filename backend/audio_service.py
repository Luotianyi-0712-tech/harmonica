"""Audio L1 service: the callable the v2 job router uses (M8d).

``backend/routers/v2.py`` already posts ``/api/jobs/audio`` → ``JOBS.submit`` →
``backend.audio_service.transcribe(...)``.  This module is the only glue between
that HTTP shell and :mod:`engine.audio`, and it is intentionally framework-free
(no FastAPI import) so it can be unit-tested and reused by a CLI.

Stages reported to the job manager (``contracts.md`` §6): decode → transcribe →
quantize → key → score.  The whole call is budgeted (90 s by default) and
cooperative cancellation is checked between stages.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Callable

from backend.errors import ApiError
from engine.audio import (
    AudioError,
    apply_to_score,
    bpm_from_onsets,
    build_score,
    decode_bytes,
    estimate_beat,
    parse_grid,
    snap_events,
    transcribe as transcribe_notes,
)
from engine.model import Score

DEFAULT_TIMEOUT = 90.0
DEFAULT_GRID = "1/16"
SILENCE_RMS = 1e-4

StageHook = Callable[[str, float, str], None]


def _noop(stage: str, progress: float, message: str) -> None:  # pragma: no cover
    return None


def _api(exc: AudioError) -> ApiError:
    return ApiError(exc.code, exc.status, exc.message, detail=exc.detail,
                    retryable=exc.retryable, stage=exc.stage)


def _stage(hook: StageHook | None, stage: str, progress: float, message: str) -> None:
    if hook is not None:
        try:
            hook(stage, progress, message)
        except Exception:  # a broken progress hook must never fail the job
            pass


def _cancelled(cancel_event) -> bool:
    return bool(cancel_event is not None and cancel_event.is_set())


def available() -> dict:
    """Which transcription engines this deployment can actually use."""
    from engine.audio import available_engines

    return {"engines": available_engines(),
            "grids": ["1/16", "1/8", "1/4", "triplet"],
            "max_seconds": 60, "min_seconds": 8, "max_bytes": 10 * 1024 * 1024,
            "scope": "mono-L1"}


def warmup() -> None:
    """Pay numba JIT / model-load cost at startup."""
    from engine.audio import warmup as _warm

    _warm()


def transcribe(data: bytes, *, filename: str = "", mode: str = "mono",
               bpm: float | None = None, grid: str = DEFAULT_GRID,
               options: dict | None = None,
               engine: str = "auto",
               on_stage: StageHook | None = None,
               cancel_event=None,
               timeout: float = DEFAULT_TIMEOUT,
               meter: str = "4/4") -> Score | None:
    """Decode → transcribe → quantize → key → Score.

    Returns a normalized :class:`~engine.model.Score` (the router renders it with
    the shared ``build_result``), or ``None`` when the job was cancelled.
    Raises :class:`backend.errors.ApiError` with the v2 codes on failure.
    """
    started = time.monotonic()
    deadline = started + max(1.0, float(timeout))
    mode = (mode or "mono").lower()
    if mode not in ("mono", "single", "melody"):
        raise ApiError("ERR_VALIDATION", 400,
                       "音频页只支持单声部主旋律（mode=mono）",
                       detail=f"mode={mode}", stage="decode")
    if _cancelled(cancel_event):
        return None

    # 1) decode -------------------------------------------------------------
    _stage(on_stage, "decode", 0.05, "正在解码音频…")
    try:
        decoded = decode_bytes(data, filename=filename)
    except AudioError as exc:
        raise _api(exc) from exc
    if _cancelled(cancel_event):
        return None

    # 2) transcribe ---------------------------------------------------------
    _stage(on_stage, "transcribe", 0.2, "正在提取主旋律…")
    try:
        tr = transcribe_notes(decoded.samples, decoded.sample_rate, engine=engine)
    except AudioError as exc:
        raise _api(exc) from exc
    if _cancelled(cancel_event):
        return None
    if time.monotonic() > deadline:
        raise ApiError("ERR_JOB_TIMEOUT", 504, "音频转录超时（90 秒）",
                       detail="transcribe stage exceeded budget", stage="transcribe")

    # 3) quantize -----------------------------------------------------------
    _stage(on_stage, "quantize", 0.55, "正在对齐节拍…")
    warnings: list[str] = list(decoded.warnings) + list(tr.warnings)
    beat_source = "user"
    beat_conf = 1.0
    if bpm is not None and float(bpm) > 0:
        beat_bpm = float(bpm)
        if not (40.0 <= beat_bpm <= 240.0):
            raise ApiError("ERR_VALIDATION", 400, "BPM 超出 40–240 范围",
                           detail=f"bpm={bpm}", stage="quantize")
    else:
        beat = estimate_beat(decoded.samples, decoded.sample_rate)
        beat_bpm = beat.bpm
        beat_source = beat.source
        beat_conf = beat.confidence
        beat_warnings = list(beat.warnings)
        if beat.source == "default":
            # humming/whistle has no percussion: fall back to note spacing
            onset_bpm, onset_conf = bpm_from_onsets(tr.notes)
            if onset_bpm != beat_bpm or onset_conf > 0:
                beat_bpm = onset_bpm
                beat_source = "onsets"
                beat_conf = onset_conf
                beat_warnings = [
                    f"未检测到稳定鼓点，按音符间隔估计约 {onset_bpm:.0f} BPM；"
                    "时值可能不准，可手动改 BPM"]
        warnings.extend(beat_warnings)

    try:
        snapped, snap_warnings = snap_events(
            tr.notes, bpm=beat_bpm, grid=parse_grid(grid) if grid else DEFAULT_GRID,
            allow_triplet=True, meter=meter)
    except AudioError as exc:
        raise _api(exc) from exc
    warnings.extend(snap_warnings)
    if not snapped:
        raise ApiError("ERR_NO_NOTES", 422,
                       "没有识别到可用的音符，请确认录音是单声部旋律",
                       detail="quantization produced no notes", stage="quantize")
    if _cancelled(cancel_event):
        return None

    # 4) key ----------------------------------------------------------------
    _stage(on_stage, "key", 0.8, "正在判断调性…")
    title = Path(filename).stem if filename else "Audio"
    score = build_score(
        snapped, bpm=beat_bpm, meter=meter or "4/4", title=title,
        source={"kind": "audio", "name": filename or "", "url": None,
                "license": None, "engine": tr.engine,
                "decoder": decoded.decoder, "duration": round(decoded.duration, 2),
                "grid": str(grid or DEFAULT_GRID), "mode": "mono"},
        warnings=warnings)
    try:
        guess = apply_to_score(score)
    except Exception as exc:  # key detection must never kill the request
        guess = None
        score.warnings.append(f"调性检测失败（{type(exc).__name__}），已默认 C 调")
    if _cancelled(cancel_event):
        return None

    # 5) score --------------------------------------------------------------
    _stage(on_stage, "score", 0.9, "正在生成口琴谱…")
    score.source.update({
        "bpm": round(float(beat_bpm), 2),
        "bpm_source": beat_source,
        "bpm_confidence": round(float(beat_conf), 3),
        "key": guess.label if guess is not None else "",
        "key_source": guess.source if guess is not None else "default",
        "key_confidence": round(float(guess.confidence), 3) if guess is not None else 0.0,
        "engine": tr.engine,
        "polyphonic_suspected": bool(tr.polyphonic_suspected),
        "overlap_ratio": round(float(tr.overlap_ratio), 3),
        "collapsed_notes": int(tr.collapsed),
        "notes": len(snapped),
        "elapsed": round(time.monotonic() - started, 2),
    })
    if tr.polyphonic_suspected:
        # keep the structured flag visible without changing the Score contract
        score.warnings.append("polyphonic_suspected=true：输入疑似多声部，只输出了主旋律")
    elif beat_conf < 0.35 and bpm is None:
        score.warnings.append("bpm_low_confidence：节拍不稳定，建议手动修改 BPM")
    return score


def analyze_file(path: str | Path, **kwargs) -> Score | None:
    """Convenience wrapper for CLI/tests (reads bytes, then :func:`transcribe`)."""
    p = Path(path)
    return transcribe(p.read_bytes(), filename=p.name, **kwargs)


__all__ = ["DEFAULT_GRID", "DEFAULT_TIMEOUT", "analyze_file", "available",
           "transcribe", "warmup"]
