"""Audio → Score (L1) support for the harmonica tab engine.

Pipeline (``docs/v2/slices/M8.md``)::

    bytes → decode.decode_bytes → transcribe.transcribe
          → quantize.estimate_beat / snap_events / build_score
          → key.apply_to_score → engine.model.Score

Scope is deliberately narrow: **single-voice melody, 8–60 s, no demucs, no
verse/chorus guessing, no multi-instrument transcription**.  Polyphonic input is
transcribed to its most confident onset line and flagged
``polyphonic_suspected`` instead of being silently "cleaned".

Everything here is CPU-only and offline; the only optional heavy pieces are
basic-pitch (230 KB ONNX model shipped in its wheel) and librosa (pyin + beat).
"""
from __future__ import annotations

from .decode import (
    MAX_BYTES,
    MAX_SECONDS,
    MIN_SECONDS,
    SAMPLE_RATE,
    AudioError,
    DecodedAudio,
    decode_bytes,
)
from .key import KeyGuess, apply_to_score, detect as detect_key
from .quantize import (
    DEFAULT_BPM,
    GRIDS,
    BeatInfo,
    SnappedNote,
    bpm_from_onsets,
    build_score,
    estimate_beat,
    parse_grid,
    snap_events,
)
from .transcribe import (
    MERGE_GAP_SECONDS,
    MIN_NOTE_SECONDS,
    NoteEvent,
    Transcription,
    available_engines,
    postprocess,
    transcribe,
    warmup,
)

AUDIO_SCHEMA = "harp-audio/v1"

__all__ = [
    "AUDIO_SCHEMA",
    "AudioError",
    "BeatInfo",
    "DEFAULT_BPM",
    "DecodedAudio",
    "GRIDS",
    "KeyGuess",
    "MAX_BYTES",
    "MAX_SECONDS",
    "MERGE_GAP_SECONDS",
    "MIN_SECONDS",
    "MIN_NOTE_SECONDS",
    "NoteEvent",
    "SAMPLE_RATE",
    "SnappedNote",
    "Transcription",
    "apply_to_score",
    "available_engines",
    "bpm_from_onsets",
    "build_score",
    "decode_bytes",
    "detect_key",
    "estimate_beat",
    "parse_grid",
    "postprocess",
    "snap_events",
    "transcribe",
    "warmup",
]
