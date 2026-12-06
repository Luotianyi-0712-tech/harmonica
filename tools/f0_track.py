"""基频跟踪与音符切分（YIN 算法，numpy 实现）。

功能：
- `yin_f0_track`: 逐帧 YIN 基频估计（带置信度）
- `segment_notes`: 把帧级 F0 切分成音符段，输出 (起, 止, MIDI, 音名, 音分偏差, 置信度)
- `steady_f0`: 单音文件稳态段基频（跳过起振与尾音）
- CLI: `python tools/f0_track.py file.wav` 自动判断单音/多音并输出

参考: de Cheveigné & Kawahara, "YIN, a fundamental frequency estimator for
speech and music", JASA 2002（差分函数 + 累积均值归一化 + 阈值搜索）。
"""

from __future__ import annotations

import argparse
import sys
import wave
from dataclasses import dataclass

import numpy as np

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def read_wav(path: str) -> tuple[np.ndarray, int]:
    with wave.open(path, "rb") as w:
        sr, ch, sw = w.getframerate(), w.getnchannels(), w.getsampwidth()
        raw = w.readframes(w.getnframes())
    if sw == 2:
        x = np.frombuffer(raw, dtype="<i2").astype(np.float64) / 32768.0
    elif sw == 4:
        x = np.frombuffer(raw, dtype="<i4").astype(np.float64) / 2147483648.0
    elif sw == 1:
        x = (np.frombuffer(raw, dtype=np.uint8).astype(np.float64) - 128.0) / 128.0
    else:
        raise ValueError(f"不支持的采样宽度 {sw}")
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    return x, sr


def _yin_frame(frame: np.ndarray, sr: int, fmin: float, fmax: float,
               threshold: float = 0.12) -> tuple[float, float]:
    """返回 (f0 Hz, 置信度 0..1)。"""
    n = len(frame)
    tau_min = max(2, int(sr / fmax))
    tau_max = min(n - 2, int(sr / fmin))
    if tau_max <= tau_min:
        return 0.0, 0.0

    # FFT 求自相关 -> 差分函数 d(tau)
    fft_size = 1 << int(np.ceil(np.log2(2 * n)))
    spec = np.fft.rfft(frame, fft_size)
    ac = np.fft.irfft(spec * np.conj(spec), fft_size)[:n]
    taus = np.arange(tau_max + 1)
    d = 2.0 * (ac[0] - ac[taus])

    # 累积均值归一化（向量化）
    cmnd = np.ones(tau_max + 1)
    cumsum = np.cumsum(d[1:])
    taus = np.arange(1, tau_max + 1)
    cmnd[1:] = np.where(cumsum > 0, d[1:] * taus / np.maximum(cumsum, 1e-12), 1.0)

    # 阈值搜索：第一个低于阈值的谷，再取其局部极小
    below = np.where(cmnd[tau_min:tau_max + 1] < threshold)[0]
    if len(below):
        tau = tau_min + int(below[0])
        while tau + 1 <= tau_max and cmnd[tau + 1] < cmnd[tau]:
            tau += 1
        best = tau
    else:
        best = int(np.argmin(cmnd[tau_min:tau_max + 1])) + tau_min
        if cmnd[best] >= 1.0:
            return 0.0, 0.0

    # 抛物线插值
    if 1 <= best < tau_max:
        y0, y1, y2 = cmnd[best - 1], cmnd[best], cmnd[best + 1]
        denom = y0 - 2 * y1 + y2
        delta = 0.5 * (y0 - y2) / denom if denom != 0 else 0.0
    else:
        delta = 0.0
    period = best + delta
    if period <= 0:
        return 0.0, 0.0
    f0 = sr / period
    conf = max(0.0, 1.0 - cmnd[best])
    return f0, conf


@dataclass
class Frame:
    t: float
    f0: float
    conf: float
    rms: float


def yin_f0_track(x: np.ndarray, sr: int, fmin: float = 65.0, fmax: float = 2400.0,
                 frame: int = 2048, hop: int = 256) -> list[Frame]:
    out: list[Frame] = []
    win = np.hanning(frame)
    for start in range(0, max(1, len(x) - frame), hop):
        seg = x[start:start + frame]
        if len(seg) < frame:
            break
        rms = float(np.sqrt(np.mean(seg ** 2)))
        f0, conf = _yin_frame(seg * win, sr, fmin, fmax)
        out.append(Frame(t=(start + frame / 2) / sr, f0=f0, conf=conf, rms=rms))
    return out


def hz_to_midi(hz: float) -> float:
    return 69.0 + 12.0 * np.log2(hz / 440.0)


def midi_to_name(midi: float) -> tuple[str, float]:
    nearest = int(round(midi))
    return f"{NOTE_NAMES[nearest % 12]}{nearest // 12 - 1}", (midi - nearest) * 100


def steady_from_frames(frames: list[Frame]) -> tuple[float, float]:
    """单音判定：取能量稳态段的中位数 F0。返回 (f0, 置信度)。"""
    voiced = [f for f in frames if f.conf > 0.7 and f.f0 > 0]
    if not voiced:
        voiced = [f for f in frames if f.f0 > 0]
    if not voiced:
        return 0.0, 0.0
    voiced.sort(key=lambda f: f.rms)
    lo = len(voiced) // 4
    hi = max(lo + 1, 3 * len(voiced) // 4)
    core = voiced[lo:hi]
    f0s = [f.f0 for f in core]
    confs = [f.conf for f in core]
    return float(np.median(f0s)), float(np.median(confs))


def steady_f0(x: np.ndarray, sr: int) -> tuple[float, float]:
    """单音文件：取能量稳态段的中位数 F0。返回 (f0, 置信度)。"""
    return steady_from_frames(yin_f0_track(x, sr))


def segment_notes(frames: list[Frame], sr: int, semitone_jump: float = 0.7,
                  min_dur: float = 0.12, rms_ratio: float = 0.12) -> list[dict]:
    """帧级 F0 -> 音符段。忽略无基频/低能量帧。"""
    peak_rms = max((f.rms for f in frames), default=0.0)
    if peak_rms <= 0:
        return []
    notes: list[dict] = []
    cur: list[Frame] = []

    def flush():
        if not cur:
            return
        dur = cur[-1].t - cur[0].t + 0.02
        if dur < min_dur:
            cur.clear()
            return
        f0s = [f.f0 for f in cur]
        confs = [f.conf for f in cur]
        med = float(np.median(f0s))
        midi = hz_to_midi(med)
        name, cents = midi_to_name(midi)
        notes.append({
            "start": round(cur[0].t, 3), "end": round(cur[-1].t, 3),
            "f0": round(med, 2), "midi": round(midi, 2),
            "note": name, "cents": round(cents, 1),
            "conf": round(float(np.median(confs)), 2),
        })
        cur.clear()

    for f in frames:
        active = f.rms >= rms_ratio * peak_rms and f.conf > 0.6 and f.f0 > 0
        if not active:
            flush()
            continue
        if cur:
            ref = float(np.median([c.f0 for c in cur]))
            if abs(hz_to_midi(f.f0) - hz_to_midi(ref)) > semitone_jump:
                flush()
        cur.append(f)
    flush()
    return notes


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("wav")
    ap.add_argument("--fmin", type=float, default=65.0)
    ap.add_argument("--fmax", type=float, default=2400.0)
    args = ap.parse_args()

    x, sr = read_wav(args.wav)
    frames = yin_f0_track(x, sr, args.fmin, args.fmax)
    notes = segment_notes(frames, sr)
    dur = len(x) / sr
    print(f"{args.wav}: {dur:.2f}s  检测到 {len(notes)} 个音符段")
    if len(notes) <= 2:
        f0, conf = steady_f0(x, sr)
        if f0 > 0:
            name, cents = midi_to_name(hz_to_midi(f0))
            print(f"  单音判定: f0={f0:.2f}Hz  {name} ({cents:+.1f} cents)  conf={conf:.2f}")
    for n in notes:
        print(f"  {n['start']:6.2f}-{n['end']:6.2f}s  f0={n['f0']:8.2f}Hz  "
              f"{n['note']:>4s} ({n['cents']:+6.1f})  conf={n['conf']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
