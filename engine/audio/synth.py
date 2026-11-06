"""Deterministic audio generators for tests, QA corpus and demos (M8e).

No files are committed: every sample is synthesised from a MIDI list so the
tests stay reviewable and the "6 positive + 2 negative" corpus can be rebuilt
anywhere (``python -m engine.audio.synth --out /tmp/audio-corpus``).

These signals are deliberately easy to transcribe (sine + short envelope) —
they test the *plumbing* (decode → notes → grid → Score), not the model's
accuracy on real music.
"""
from __future__ import annotations

import argparse
import io
import wave

import numpy as np

from .decode import SAMPLE_RATE


def midi_hz(midi: float) -> float:
    return float(440.0 * 2.0 ** ((float(midi) - 69.0) / 12.0))


def tone_sequence(midis, *, sr: int = SAMPLE_RATE, note_seconds: float = 0.5,
                  gap_seconds: float = 0.08, amplitude: float = 0.3,
                  vibrato: float = 0.0) -> np.ndarray:
    """A legato-ish monophonic melody, one sine partial per note."""
    midis = [int(m) for m in midis]
    n_note = max(64, int(sr * note_seconds))
    n_gap = max(0, int(sr * gap_seconds))
    total = (n_note + n_gap) * max(1, len(midis)) + sr // 2
    y = np.zeros(total, dtype=np.float32)
    t = np.arange(n_note) / float(sr)
    attack = np.minimum(1.0, t / 0.02)
    release = np.minimum(1.0, np.maximum(0.0, (n_note / float(sr) - t)) / 0.05)
    for i, midi in enumerate(midis):
        freq = midi_hz(midi)
        phase = 2 * np.pi * freq * t
        if vibrato:
            phase = phase + vibrato * np.sin(2 * np.pi * 5.5 * t)
        start = i * (n_note + n_gap)
        seg = min(n_note, total - start)
        if seg <= 0:
            continue
        y[start:start + seg] += (amplitude * attack[:seg] * release[:seg]
                                 * np.sin(phase[:seg])).astype(np.float32)
    return np.clip(y, -1.0, 1.0).astype(np.float32)


def click_track(bpm: float = 120.0, seconds: float = 10.0,
                sr: int = SAMPLE_RATE) -> np.ndarray:
    """Impulse train at ``bpm`` (for beat-tracker tests)."""
    y = np.zeros(int(sr * seconds), dtype=np.float32)
    period = 60.0 / float(bpm)
    n = 0
    while n * period < seconds:
        i = int(n * period * sr)
        y[i:i + 160] = 0.8
        n += 1
    return y


def silence(seconds: float = 10.0, sr: int = SAMPLE_RATE) -> np.ndarray:
    return np.zeros(int(sr * seconds), dtype=np.float32)


def white_noise(seconds: float = 10.0, sr: int = SAMPLE_RATE,
                amplitude: float = 0.2, seed: int = 7) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return (amplitude * rng.standard_normal(int(sr * seconds))).astype(np.float32)


def to_wav_bytes(y: np.ndarray, sr: int = SAMPLE_RATE, channels: int = 1) -> bytes:
    """Encode float32 mono in -1..1 as 16-bit PCM WAV bytes (stdlib only)."""
    y = np.asarray(y, dtype=np.float32).reshape(-1)
    pcm = np.clip(y, -1.0, 1.0)
    pcm = (pcm * 32767.0).astype("<i2")
    if channels > 1:
        pcm = np.repeat(pcm, channels)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(int(sr))
        wf.writeframes(pcm.tobytes())
    return buf.getvalue()


def melody_wav(midis, *, sr: int = SAMPLE_RATE, note_seconds: float = 0.5,
               **kwargs) -> bytes:
    return to_wav_bytes(tone_sequence(midis, sr=sr, note_seconds=note_seconds, **kwargs), sr)


# A short C-major-ish phrase used across tests (>8 s so decode accepts it).
C_MAJOR_PHRASE = [60, 62, 64, 65, 67, 69, 71, 72, 72, 71, 69, 67,
                  65, 64, 62, 60, 64, 67, 72, 67, 64, 60, 60, 60]


def main(argv=None) -> int:  # pragma: no cover - CLI convenience
    ap = argparse.ArgumentParser(description="generate the audio L1 test corpus")
    ap.add_argument("--out", default="/tmp/audio-corpus")
    args = ap.parse_args(argv)
    from pathlib import Path

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    samples = {
        "pos_hum.wav": tone_sequence(C_MAJOR_PHRASE, note_seconds=0.45, vibrato=0.4),
        "pos_whistle.wav": tone_sequence([72, 74, 76, 77, 79, 81] * 3, note_seconds=0.5),
        "neg_silence.wav": silence(10.0),
        "neg_noise.wav": white_noise(10.0),
    }
    for name, y in samples.items():
        (out / name).write_bytes(to_wav_bytes(y))
    print(f"wrote {len(samples)} files to {out}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
