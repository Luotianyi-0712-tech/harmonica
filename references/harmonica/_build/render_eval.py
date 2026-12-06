#!/usr/bin/env python3
"""A/B render + objective metrics for the harmonica playback sets.

Renders the first 8 bars of 《小星星》 (Twinkle Twinkle, C major, 96 BPM) twice:
  A_old_chromatic_C.wav      -> references/harmonica/chromatic_C  (current set:
                                steady-state 2.5 s loops, attack cut)
  B_new_chromatic_real.wav   -> references/harmonica/chromatic_real (new set:
                                real attack/breath/decay, ±2 semitone multisample)
  AB_compare.wav             -> A, 1.2 s gap, B (single-file listening test)

then measures per note: attack time (10→90 % smoothed envelope), spectral
centroid, f0 error vs 12-TET, RMS dBFS, approximate LUFS (BS.1770-4 K-weighting)
and high-band (>4 kHz) energy ratio. Writes metrics.json next to the WAVs.
"""
from __future__ import annotations

import json
import math
import os
import sys

import numpy as np
import soundfile as sf
from scipy.signal import butter, sosfilt, lfilter

import librosa

HERE = os.path.dirname(os.path.abspath(__file__))
HARP = os.path.dirname(HERE)
OUT = os.path.join(HARP, "_eval")
SETS = {"old_chromatic_C": os.path.join(HARP, "chromatic_C"),
        "new_chromatic_real": os.path.join(HARP, "chromatic_real")}

SR = 44100
TEMPO = 96
BEAT = 60.0 / TEMPO
# 《小星星》前 8 小节 (each bar = 4 beats); (midi, beats)
MELODY = [
    (60, 1), (60, 1), (67, 1), (67, 1), (69, 1), (69, 1), (67, 2),   # 1-2
    (65, 1), (65, 1), (64, 1), (64, 1), (62, 1), (62, 1), (60, 2),   # 3-4
    (60, 1), (60, 1), (67, 1), (67, 1), (69, 1), (69, 1), (67, 2),   # 5-6
    (65, 1), (65, 1), (64, 1), (64, 1), (62, 1), (62, 1), (60, 2),   # 7-8
]

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def name_of(m: int) -> str:
    return f"{NOTE_NAMES[m % 12]}{m // 12 - 1}"


def fname(m: int) -> str:
    return name_of(m).replace("#", "s") + ".wav"


def midi_f0(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def load_set(set_dir):
    with open(os.path.join(set_dir, "manifest.json"), encoding="utf-8") as fh:
        man = json.load(fh)
    samples = {}
    for e in man["files"]:
        if "midi" not in e:
            continue
        y, sr = sf.read(os.path.join(set_dir, e["file"]), dtype="float64",
                        always_2d=False)
        if y.ndim > 1:
            y = y.mean(axis=1)
        if sr != SR:
            y = librosa.resample(y, orig_sr=sr, target_sr=SR)
        key = int(e["midi"])
        # keep the middle velocity layer if several exist
        if key not in samples or e.get("velocity", 2) == 2:
            samples[key] = dict(y=y, entry=e)
    return man, samples


def nearest(samples, midi):
    m = min(samples, key=lambda k: abs(k - midi))
    return m, samples[m]


def render(samples, path):
    total = sum(b for _, b in MELODY) * BEAT + 2.0
    buf = np.zeros(int(total * SR) + SR)
    t = 0.0
    segs = []
    for midi, beats in MELODY:
        dur = beats * BEAT
        src_midi, s = nearest(samples, midi)
        rate = 2 ** ((midi - src_midi) / 12)
        y = s["y"]
        if rate != 1.0:
            y = librosa.resample(y, orig_sr=SR, target_sr=int(SR / rate))
        n = min(len(y), int(dur * SR))
        seg = y[:n].copy()
        fade = min(int(0.030 * SR), len(seg))
        seg[-fade:] *= np.linspace(1, 0, fade)
        if len(seg) < fade + 8:          # very short note -> keep at least 30 ms
            seg = np.pad(seg, (0, fade + 8 - len(seg)))
            seg[-fade:] *= np.linspace(1, 0, fade)
        start = int(t * SR)
        buf[start:start + len(seg)] += seg
        segs.append(dict(midi=midi, name=name_of(midi), start=start, end=start + len(seg),
                         src_midi=src_midi, rate=rate))
        t += dur
    peak = float(np.max(np.abs(buf)))
    if peak > 0.9:
        buf *= 0.9 / peak
    sf.write(path, buf.astype(np.float32), SR, subtype="PCM_16")
    return buf, segs


# ---- metrics -------------------------------------------------------------
def env_attack_ms(seg):
    win = int(0.010 * SR)
    env = np.sqrt(np.convolve(seg ** 2, np.ones(win) / win, mode="same"))
    peak = float(np.max(env))
    if peak <= 0:
        return 0.0
    i10 = int(np.argmax(env > 0.10 * peak))
    i90 = int(np.argmax(env > 0.90 * peak))
    return round(max(0.0, (i90 - i10) / SR * 1000.0), 1)


def centroid(seg):
    c = librosa.feature.spectral_centroid(y=seg, sr=SR, n_fft=2048)
    return float(np.median(c))


def band_ratio(seg, lo=4000):
    S = np.abs(librosa.stft(seg, n_fft=2048)) ** 2
    freqs = librosa.fft_frequencies(sr=SR, n_fft=2048)
    hi = S[freqs >= lo].sum()
    tot = S.sum() + 1e-12
    return float(hi / tot)


def rms_db(seg):
    return round(20 * math.log10(math.sqrt(np.mean(seg ** 2)) + 1e-12), 2)


def lufs_approx(seg):
    """BS.1770-4 K-weighting, 400 ms blocks / 75 % overlap, -70 & -10 gating."""
    # 44.1 kHz coefficient set (pyloudnorm / BS.1770)
    b1 = np.array([1.53512485958697, -2.69169618940638, 1.19839281085285])
    a1 = np.array([1.0, -1.69065929318241, 0.73248077421585])
    b2 = np.array([1.0, -2.0, 1.0])
    a2 = np.array([1.0, -1.99004745483398, 0.99007225036621])
    y = lfilter(b1, a1, seg)
    y = lfilter(b2, a2, y)
    bs = int(0.4 * SR)
    hop = int(0.1 * SR)
    if len(y) < bs:
        y = np.pad(y, (0, bs - len(y)))
    blocks = [y[i:i + bs] for i in range(0, len(y) - bs + 1, hop)]
    ms = np.array([np.mean(b ** 2) for b in blocks])
    l = -0.691 + 10 * np.log10(ms + 1e-12)
    l = l[l > -70]
    if not len(l):
        return -70.0
    rel = l.mean() - 10
    l = l[l > rel]
    if not len(l):
        return -70.0
    return round(float(-0.691 + 10 * np.log10(np.mean(10 ** ((l + 0.691) / 10)))), 1)


def rms_window(seg, a, b):
    w = seg[int(a * SR):int(b * SR)]
    if len(w) < 64:
        return 0.0
    return float(np.sqrt(np.mean(w ** 2)))


def measure(buf, segs):
    rows = []
    for s in segs:
        seg = buf[s["start"]:s["end"]]
        if len(seg) < 2048:
            continue
        core = seg[int(len(seg) * 0.15):int(len(seg) * 0.70)]
        f = librosa.yin(core, fmin=86, fmax=2000, sr=SR, frame_length=2048)
        f0 = float(np.median(f))
        cents = 1200 * math.log2(f0 / midi_f0(s["midi"]))
        # --- timbre / envelope diagnostics (the real A/B story) ---
        onset_e = rms_window(seg, 0.0, 0.05)
        steady_e = rms_window(seg, 0.30, 0.50) + 1e-12
        tail_e = rms_window(seg, 1.50, 1.90) + 1e-12
        c_early = centroid(seg[: int(0.12 * SR)]) if len(seg) > int(0.12 * SR) else centroid(seg)
        c_sus = centroid(seg[int(0.30 * SR):int(0.80 * SR)]) if len(seg) > int(0.80 * SR) else centroid(seg)
        fv = 1200 * np.log2(f / midi_f0(s["midi"]))
        # time to reach 50 % of the 0.3-0.5 s steady RMS (clean "was the attack cut?")
        t50 = None
        w = int(0.010 * SR)
        env = np.sqrt(np.convolve(seg ** 2, np.ones(w) / w, mode="same"))
        thr = 0.5 * steady_e
        idx = np.argmax(env > thr)
        t50 = round(idx / SR * 1000.0, 1) if thr > 0 else 0.0
        rows.append(dict(note=s["name"], midi=s["midi"], src_midi=s["src_midi"],
                         attack_ms=env_attack_ms(seg), attack_t50_ms=t50,
                         centroid_hz=round(centroid(seg)),
                         f0=round(f0, 2), cents_error=round(cents, 2),
                         rms_dbfs=rms_db(seg), lufs_approx=lufs_approx(seg),
                         hf_ratio=round(band_ratio(seg), 4),
                         onset_energy_ratio=round(onset_e / steady_e, 3),
                         decay_ratio=round(tail_e / steady_e, 3),
                         centroid_attack_delta_hz=round(c_early - c_sus),
                         f0_std_cents=round(float(np.std(fv)), 2)))
    return rows


def summarize(rows):
    def med(k):
        return round(float(np.median([r[k] for r in rows])), 2)

    def pct(k):
        v = sorted(r[k] for r in rows)
        return [round(v[0], 2), round(v[-1], 2)]
    return dict(n=len(rows),
                attack_ms_median=med("attack_ms"), attack_ms_range=pct("attack_ms"),
                attack_present_ratio=round(float(np.mean([r["attack_ms"] >= 10 for r in rows])), 2),
                attack_t50_ms_median=med("attack_t50_ms"),
                attack_t50_ms_range=pct("attack_t50_ms"),
                centroid_hz_median=med("centroid_hz"),
                cents_error_abs_median=round(float(np.median([abs(r["cents_error"]) for r in rows])), 2),
                cents_error_abs_max=round(max(abs(r["cents_error"]) for r in rows), 2),
                rms_dbfs_median=med("rms_dbfs"),
                lufs_approx_median=med("lufs_approx"),
                hf_ratio_median=med("hf_ratio"),
                onset_energy_ratio_median=med("onset_energy_ratio"),
                decay_ratio_median=med("decay_ratio"),
                centroid_attack_delta_hz_median=med("centroid_attack_delta_hz"),
                f0_std_cents_median=med("f0_std_cents"))


def analyze_set_files(set_dir, man):
    """Characterise the *files themselves* (not the rendered notes)."""
    rows = []
    for e in man["files"]:
        if "midi" not in e:
            continue
        y, sr = sf.read(os.path.join(set_dir, e["file"]), dtype="float64", always_2d=False)
        if y.ndim > 1:
            y = y.mean(axis=1)
        if sr != SR:
            y = librosa.resample(y, orig_sr=sr, target_sr=SR)
        steady = rms_window(y, 0.30, 0.50) + 1e-12
        onset = rms_window(y, 0.0, 0.05)
        tail = rms_window(y, 1.50, 1.90) + 1e-12
        w = int(0.010 * SR)
        env = np.sqrt(np.convolve(y ** 2, np.ones(w) / w, mode="same"))
        t50 = round(float(np.argmax(env > 0.5 * steady)) / SR * 1000.0, 1)
        rows.append(dict(note=e["note"], midi=e["midi"], t50_ms=t50,
                         onset_ratio=round(onset / steady, 3),
                         decay_ratio=round(tail / steady, 3),
                         centroid_early=round(centroid(y[: int(0.12 * SR)])),
                         centroid_sustain=round(centroid(y[int(0.3 * SR):int(0.8 * SR)]))))
    n = len(rows)
    return dict(n=n,
                t50_ms_median=round(float(np.median([r["t50_ms"] for r in rows])), 1),
                onset_ratio_median=round(float(np.median([r["onset_ratio"] for r in rows])), 3),
                decay_ratio_median=round(float(np.median([r["decay_ratio"] for r in rows])), 3),
                centroid_attack_delta_hz_median=round(float(np.median(
                    [r["centroid_early"] - r["centroid_sustain"] for r in rows]))),
                files=rows)


def main():
    os.makedirs(OUT, exist_ok=True)
    result = {}
    bufs = {}
    for tag, d in SETS.items():
        man, samples = load_set(d)
        buf, segs = render(samples, os.path.join(OUT, f"{'A' if tag.startswith('old') else 'B'}_{tag}.wav"))
        rows = measure(buf, segs)
        result[tag] = dict(manifest_processing=man.get("processing"),
                           files=len(man["files"]), notes=len(rows),
                           set_level=analyze_set_files(d, man),
                           summary=summarize(rows), per_note=rows)
        bufs[tag] = buf
        print(f"[{tag}] notes={len(rows)} " + json.dumps(result[tag]["summary"], ensure_ascii=False))
    # combined listening file: A, gap, B
    gap = np.zeros(int(1.2 * SR))

    def to_lufs(x, target=-18.0):
        cur = lufs_approx(x)
        return x * 10 ** ((target - cur) / 20) if cur > -70 else x

    combo = np.concatenate([to_lufs(bufs["old_chromatic_C"]), gap,
                            to_lufs(bufs["new_chromatic_real"])])
    sf.write(os.path.join(OUT, "AB_compare.wav"), combo.astype(np.float32), SR, subtype="PCM_16")
    with open(os.path.join(OUT, "metrics.json"), "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=2)
    print("wrote", os.path.join(OUT, "metrics.json"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
