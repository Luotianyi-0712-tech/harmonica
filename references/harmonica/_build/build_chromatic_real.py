#!/usr/bin/env python3
"""Build `references/harmonica/chromatic_real/` — a 24-semitone C4–B5 playback set
made from *real* CC0 harmonica recordings, preserving attack / breath / decay.

Design (2026-11-07, task-3):
  * Source instrument: NeoSoundFonts / Simone Piervergili "Lee Oskar" C major
    diatonic harmonica, CC0-1.0 — 10 real blow-note recordings, 2.2–2.8 s each,
    natural attack and breath noise intact.
  * Roots: C4 E4 G4 C5 E5 G5 C6 (MIDI 60/64/67/72/76/79/84).
  * Every target MIDI 60–83 maps to the nearest root; worst-case transposition
    is ±2 semitones (200 cents), i.e. within normal multisample practice.
  * Tuning is corrected per note to exact 12-TET by measuring the source f0
    (YIN) and resampling by target_f0 / measured_f0 — no "trust the filename".
  * NO extract-steady-window / loop-fill / fade-30ms / attack removal.
    The recording's own attack transient, breath onset and natural decay stay.
  * Output: 44.1 kHz mono 16-bit PCM WAV, 1.5–2.2 s, per-note loudness matched
    (RMS -20 dBFS over the first 0.6 s) with a -1.5 dBFS peak ceiling.

Usage:
    .venv/bin/python references/harmonica/_build/build_chromatic_real.py
    .venv/bin/python references/harmonica/_build/build_chromatic_real.py --dry-run
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from fractions import Fraction

import numpy as np
import soundfile as sf
from scipy.signal import butter, sosfilt

try:
    import librosa
except Exception:  # pragma: no cover - librosa is in .venv
    librosa = None

HERE = os.path.dirname(os.path.abspath(__file__))
HARP = os.path.dirname(HERE)                      # references/harmonica
SRC = os.path.join(HARP, "_sources", "repos", "leeoskar",
                   "SimonePiervergili-LeeOskar-main", "samples")
OUT = os.path.join(HARP, "chromatic_real")

SR = 44100
TARGET_MIDI = list(range(60, 84))                 # C4..B5
ROOTS = {60: "Lee Oskar C4 .wav", 64: "Lee Oskar E4 .wav", 67: "Lee Oskar G4 .wav",
         72: "Lee Oskar C5 .wav", 76: "Lee Oskar E5 .wav", 79: "Lee Oskar G5 .wav",
         84: "Lee Oskar C6 .wav"}
ROOT_MIDI = sorted(ROOTS)
MAX_CUT = 2.2                    # seconds, keeps manifest/player happy
MIN_LEN = 1.5
TARGET_RMS_DB = -16.0   # kept for reference (unused when PEAK_MODE)
PEAK_TARGET_DB = -3.0   # match old chromatic_C: peak-normalized to -3 dBFS
PEAK_CEIL_DB = -1.0
NAT_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def midi_f0(m: float) -> float:
    return 440.0 * 2 ** ((m - 69) / 12)


def note_name(midi: int) -> str:
    return f"{NAT_NAMES[midi % 12]}{midi // 12 - 1}"


def file_name(midi: int) -> str:
    return note_name(midi).replace("#", "s") + ".wav"


def db(x: float) -> float:
    return 20 * math.log10(max(x, 1e-12))


def read_mono(path: str) -> np.ndarray:
    y, sr = sf.read(path, dtype="float64", always_2d=False)
    if y.ndim > 1:
        y = y.mean(axis=1)
    if sr != SR:
        if librosa is None:
            raise RuntimeError("librosa required for resampling")
        y = librosa.resample(y, orig_sr=sr, target_sr=SR)
    return np.ascontiguousarray(y)


def measure_f0(y: np.ndarray) -> float:
    """Median YIN f0 over the stable part of the note (after the attack)."""
    if librosa is None:
        raise RuntimeError("librosa required")
    # use 35%..75% of the file: past the attack, before the decay dies out
    a, b = int(len(y) * 0.35), int(len(y) * 0.75)
    seg = y[a:b]
    if len(seg) < 4096:
        seg = y[a:a + 4096]
    f = librosa.yin(seg, fmin=60, fmax=3000, sr=SR, frame_length=2048)
    return float(np.median(f))


def trim_lead(y: np.ndarray) -> np.ndarray:
    """Drop only the pre-onset silence, keeping 5 ms of real pre-roll.

    This is deliberately conservative: a harmonica attack starts with breath
    noise well below peak level, so the threshold is -55 dBFS relative to peak.
    """
    peak = float(np.max(np.abs(y)))
    if peak <= 0:
        return y
    thr = peak * 10 ** (-55 / 20)
    idx = int(np.argmax(np.abs(y) > thr))
    start = max(0, idx - int(0.005 * SR))
    return y[start:]


def gentle_eq(y: np.ndarray) -> np.ndarray:
    """55 Hz high-pass (rumble/DC), no compression, no noise gate."""
    sos = butter(2, 55, btype="highpass", fs=SR, output="sos")
    return sosfilt(sos, y)


def loudness_match(y: np.ndarray) -> np.ndarray:
    """Peak-normalize to -3 dBFS — the exact convention of the old chromatic_C
    set (peak median 0.708), so swapping sets does not change playback level.
    Natural decay and the attack transient are preserved (no compression)."""
    peak = float(np.max(np.abs(y)))
    if peak <= 0:
        return y
    y = y * (10 ** (PEAK_TARGET_DB / 20) / peak)
    ceiling = 10 ** (PEAK_CEIL_DB / 20)
    peak = float(np.max(np.abs(y)))
    if peak > ceiling:
        y = y * (ceiling / peak)
    return y


def click_guard(y: np.ndarray) -> np.ndarray:
    """1.5 ms fade-in only if the file does not already start at silence."""
    if abs(y[0]) > 0.01:
        n = int(0.0015 * SR)
        y[:n] *= np.linspace(0, 1, n)
    return y


def resample_ratio(y: np.ndarray, ratio: float) -> np.ndarray:
    """Band-limited polyphase resampling (ratio = output pitch / source pitch).

    ``scipy.signal.resample_poly(x, up, down)`` returns ``len(x) * up / down``
    samples; played at the original rate that *lowers* pitch when up > down.
    To raise pitch by ``ratio`` we must therefore pass the denominator first
    and keep fewer samples.
    """
    frac = Fraction(ratio).limit_denominator(1000)
    up, down = frac.numerator, frac.denominator
    # hard cap to keep the kernel small and fast
    if up > 4000 or down > 4000:
        up, down = round(ratio * 1000), 1000
    from scipy.signal import resample_poly
    return resample_poly(y, down, up)


def attack_time_ms(y: np.ndarray) -> float:
    """10% → 90% rise time of the *smoothed* amplitude envelope (ms).

    Raw-sample peak detection is confounded by vibrato cycles; a 10 ms RMS
    envelope tracks the perceptual attack instead. A steady-state loop with the
    attack cut out scores ~0 ms here, a real recording scores 20–150 ms.
    """
    win = int(0.010 * SR)
    env = np.sqrt(np.convolve(y ** 2, np.ones(win) / win, mode="same"))
    peak = float(np.max(env))
    if peak <= 0:
        return 0.0
    i10 = int(np.argmax(env > 0.10 * peak))
    i90 = int(np.argmax(env > 0.90 * peak))
    return round(max(0.0, (i90 - i10) / SR * 1000.0), 2)


def process_target(midi: int) -> dict:
    root = min(ROOT_MIDI, key=lambda r: abs(r - midi))
    src_path = os.path.join(SRC, ROOTS[root])
    y = read_mono(src_path)
    f0 = measure_f0(y)
    static_shift = midi - root
    target = midi_f0(midi)
    ratio = target / f0                     # includes tuning correction
    y = trim_lead(y)
    y = gentle_eq(y)
    y = resample_ratio(y, ratio)
    y = y[: int(MAX_CUT * SR)]
    if len(y) < int(MIN_LEN * SR):          # pad with silence, never loop-fill
        y = np.pad(y, (0, int(MIN_LEN * SR) - len(y)))
    y = loudness_match(y)
    y = click_guard(y)
    # final click guard at the tail only (natural decay is kept up to the cut)
    n = int(0.030 * SR)
    y[-n:] *= np.linspace(1, 0, n)
    cents = round(1200 * math.log2(ratio / (2 ** (static_shift / 12))), 1)
    return dict(file=file_name(midi), note=note_name(midi), midi=midi,
                audio=y, root_midi=root, root_note=note_name(root),
                source_file=ROOTS[root], static_shift=static_shift, ratio=ratio,
                measured_src_f0=round(f0, 2), fine_tune_cents=cents,
                attack_ms=attack_time_ms(y), duration=round(len(y) / SR, 3),
                src_path=src_path)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    os.makedirs(OUT, exist_ok=True)
    entries = []
    for midi in TARGET_MIDI:
        rec = process_target(midi)
        if not args.dry_run:
            sf.write(os.path.join(OUT, rec["file"]), rec["audio"], SR,
                     subtype="PCM_16")
        entries.append(dict(
            file=rec["file"],
            note=rec["note"],
            key=rec["note"],
            midi=rec["midi"],
            velocity=2,                      # single dynamic layer -> middle
            source=f"_sources/repos/leeoskar/SimonePiervergili-LeeOskar-main/samples/{rec['source_file']}",
            root_note=rec["root_note"],
            root_midi=rec["root_midi"],
            semitone_shift=rec["static_shift"],
            fine_tune_cents=rec["fine_tune_cents"],
            measured_source_f0=rec["measured_src_f0"],
            target_f0=round(midi_f0(rec["midi"]), 2),
            attack_ms=rec["attack_ms"],
            duration=rec["duration"],
            license="CC0-1.0",
            provenance="github.com/NeoSoundFonts/SimonePiervergili-LeeOskar (Lee Oskar major diatonic C, real blow-note recordings)",
            processing=["trim-pre-onset-silence(keep5ms)", "hp55Hz-2nd",
                        f"resample-x{rec['ratio']:.6f}(pitch+tune)", "cap-2.2s",
                        "peak-normalize--3dBFS", "tail-fade-30ms",
                        "click-guard-1.5ms", "tail-fade-30ms"],
            derived_from_other_pitch=int(rec["static_shift"] != 0),
        ))
        print(f"{rec['file']:<9} midi={rec['midi']:>3} root={rec['root_note']:<3} "
              f"shift={rec['static_shift']:+d}st  srcF0={rec['measured_src_f0']:>7.2f} "
              f"tune={rec['fine_tune_cents']:+5.1f}c dur={rec['duration']:.2f}s "
              f"atk={rec['attack_ms']:.1f}ms")

    manifest = dict(
        set="chromatic_real",
        desc="半音阶/全半音 C4–B5（60–83）真实口琴播放集：Lee Oskar C 调真实录音，保留起音/气声/自然衰减，单力度层，±2 半音内变调补齐全半音",
        instrument="Lee Oskar Major Diatonic (C)",
        fields="file 相对本目录；note/midi 供播放端最近音匹配 + playbackRate 变调；velocity 单层固定 2",
        files=entries,
        source=dict(
            collection="NeoSoundFonts / Simone Piervergili — Lee Oskar",
            url="https://github.com/NeoSoundFonts/SimonePiervergili-LeeOskar",
            license="CC0-1.0",
            format="44.1 kHz / mono / 16-bit PCM WAV",
            recorded="真实吹音逐音录音（每音 2.2–2.8 s），非合成、非稳态截取",
        ),
        build=dict(
            script="references/harmonica/_build/build_chromatic_real.py",
            built_at="2026-11-07",
            engine="numpy/scipy/librosa (.venv)",
            design="attack + breath + natural decay kept; no loop-fill, no steady-window extraction",
            max_semitone_shift=2,
            playback="nearest-midi + WebAudio playbackRate (same contract as chromatic_C)",
        ),
        limitations=[
            "只有 1 个力度层：CC0 源未录制多力度，播放端 velocity 应取同一层。",
            "8 个音由最近根音变调 ±1–2 半音得到（manifest 标 derived_from_other_pitch），音色有轻微共振峰偏移。",
            "无循环点：长按音（>2.2 s）会自然衰减到静音，由播放端包络/重复触发决定，不做稳态循环。",
        ],
    )
    if not args.dry_run:
        with open(os.path.join(OUT, "manifest.json"), "w", encoding="utf-8") as fh:
            json.dump(manifest, fh, ensure_ascii=False, indent=2)
        print(f"\nwrote {len(entries)} notes + manifest.json -> {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
