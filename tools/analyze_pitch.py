"""单音/音阶素材的音高分析工具。

对 WAV 做：能量起音检测（切分音符）→ 每段自相关基频估计 → 输出音名。
用于验证下载的口琴参考素材/音阶录音的实际音高，并给切片定音。

用法:
    python tools/analyze_pitch.py <file.wav> [--slice out_dir] [--min-dur 0.15]

依赖: numpy + 标准库 wave。
"""

from __future__ import annotations

import argparse
import sys
import wave
from pathlib import Path

import numpy as np

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def read_wav(path: str) -> tuple[np.ndarray, int]:
    with wave.open(path, "rb") as w:
        sr = w.getframerate()
        n = w.getnframes()
        ch = w.getnchannels()
        sw = w.getsampwidth()
        raw = w.readframes(n)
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


def f0_autocorr(x: np.ndarray, sr: int, fmin: float = 60.0, fmax: float = 1200.0) -> float:
    """归一化自相关基频估计（AMDF 风格），返回 Hz，失败返回 0。"""
    if len(x) < 1024:
        return 0.0
    x = x - x.mean()
    # 限制分析窗口，兼顾低频下限
    win = x[: min(len(x), sr * 2)]
    n = len(win)
    ac = np.correlate(win, win, mode="full")[n - 1:]
    if ac[0] <= 0:
        return 0.0
    ac = ac / ac[0]
    lag_min = max(2, int(sr / fmax))
    lag_max = min(n - 1, int(sr / fmin))
    if lag_max <= lag_min:
        return 0.0
    seg = ac[lag_min:lag_max]
    peak = int(np.argmax(seg)) + lag_min
    # 抛物线插值细化
    if 1 <= peak < len(ac) - 1:
        y0, y1, y2 = ac[peak - 1], ac[peak], ac[peak + 1]
        denom = y0 - 2 * y1 + y2
        delta = 0.5 * (y0 - y2) / denom if denom != 0 else 0.0
    else:
        delta = 0.0
    lag = peak + delta
    if lag <= 0 or ac[peak] < 0.3:
        return 0.0
    return sr / lag


def hz_to_note(hz: float) -> tuple[str, float, int]:
    """Hz -> (音名, 与十二平均律的音分偏差, MIDI 号)"""
    if hz <= 0:
        return ("?", 0.0, -1)
    midi = 69 + 12 * np.log2(hz / 440.0)
    nearest = int(round(midi))
    cents = (midi - nearest) * 100
    return (f"{NOTE_NAMES[nearest % 12]}{nearest // 12 - 1}", cents, nearest)


def detect_onsets(x: np.ndarray, sr: int, hop: int = 256,
                  thresh_ratio: float = 0.35, min_dur: float = 0.15) -> list[tuple[int, int]]:
    """能量包络起音检测：返回 (start_sample, end_sample) 列表。"""
    n_frames = max(1, (len(x) - 1024) // hop)
    energy = np.array([
        np.sqrt(np.mean(x[i * hop:i * hop + 1024] ** 2)) for i in range(n_frames)
    ])
    if energy.max() <= 0:
        return []
    env = energy / energy.max()
    active = env > thresh_ratio
    segments = []
    i = 0
    while i < len(active):
        if active[i]:
            j = i
            while j < len(active) and active[j]:
                j += 1
            start = i * hop
            end = min(len(x), j * hop + 1024)
            if (end - start) / sr >= min_dur:
                segments.append((start, end))
            i = j
        else:
            i += 1
    return segments


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("wav")
    ap.add_argument("--slice", help="把检测到的音符段切片输出到目录")
    ap.add_argument("--min-dur", type=float, default=0.15)
    ap.add_argument("--fmin", type=float, default=60.0)
    ap.add_argument("--fmax", type=float, default=1200.0)
    args = ap.parse_args()

    x, sr = read_wav(args.wav)
    dur = len(x) / sr
    print(f"{args.wav}: {dur:.2f}s, sr={sr}, peak={np.abs(x).max():.3f}")

    segs = detect_onsets(x, sr, min_dur=args.min_dur)
    print(f"检测到 {len(segs)} 段")
    out_dir = Path(args.slice) if args.slice else None
    if out_dir:
        out_dir.mkdir(parents=True, exist_ok=True)

    for k, (a, b) in enumerate(segs):
        seg = x[a:b]
        f0 = f0_autocorr(seg, sr, args.fmin, args.fmax)
        name, cents, midi = hz_to_note(f0)
        print(f"  [{k:02d}] {a / sr:6.2f}-{b / sr:6.2f}s  f0={f0:7.2f}Hz  "
              f"{name:>4s} ({cents:+6.1f} cents)  midi={midi}")
        if out_dir:
            import wave as _wave
            with _wave.open(str(out_dir / f"seg_{k:02d}_{name.replace('#', 's')}.wav"), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(sr)
                w.writeframes((seg * 32767).astype("<i2").tobytes())
    return 0


if __name__ == "__main__":
    sys.exit(main())
