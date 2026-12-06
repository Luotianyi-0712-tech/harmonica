"""检测音频是否为复音（tremolo）口琴：包络在 3–12 Hz 的深度调制。

原理：复音口琴每个孔两片簧片相差几音分，产生 ~4–8 Hz 的拍频（振幅调制），
调制深度接近 100%；单音口琴/半音阶口琴无此拍频（手震音是人为且频率更低、
伴随音高调制）。取稳态段包络做 FFT，输出主拍频与调制深度。

用法: python tools/tremolo_detect.py <file.wav> [file2.wav ...]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from f0_track import read_wav  # noqa: E402


def tremolo_metrics(x: np.ndarray, sr: int) -> dict:
    # 取能量最高的 2 秒稳态段（帧 RMS + 滑窗和，O(n)）
    hop = 256
    n_frames = max(1, len(x) // hop)
    rms = np.sqrt((x[:n_frames * hop].reshape(n_frames, hop) ** 2).mean(axis=1))
    win_frames = max(1, min(n_frames, int(2.0 * sr / hop)))
    csum = np.cumsum(rms)
    window_sums = csum[win_frames - 1:] - np.concatenate(([0.0], csum[:-win_frames]))
    start_frame = int(np.argmax(window_sums)) if len(window_sums) else 0
    start = start_frame * hop
    win = min(int(2.0 * sr), len(x) - start)
    seg = x[start:start + win]

    # 包络：全波整流 + 低通（20Hz 以下分析）
    env = np.abs(seg)
    k = max(3, int(sr / 200))
    env = np.convolve(env, np.ones(k) / k, mode="same")
    env = env - env.mean()
    if env.std() <= 0:
        return {"tremolo_hz": 0.0, "depth": 0.0}

    spec = np.abs(np.fft.rfft(env * np.hanning(len(env))))
    freqs = np.fft.rfftfreq(len(env), 1 / sr)
    band = (freqs >= 2.5) & (freqs <= 14.0)
    if not band.any():
        return {"tremolo_hz": 0.0, "depth": 0.0}
    idx = np.argmax(spec[band])
    trem_hz = float(freqs[band][idx])
    # 调制深度：2.5–14Hz 峰值幅度 / 直流幅度
    depth = float(spec[band][idx] * 2 / len(env) / (np.abs(seg).mean() + 1e-12))
    return {"tremolo_hz": round(trem_hz, 2), "depth": round(min(depth, 1.5), 3)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("wav", nargs="+")
    args = ap.parse_args()
    for f in args.wav:
        x, sr = read_wav(f)
        m = tremolo_metrics(x, sr)
        flag = "← 疑似复音(深拍频)" if m["depth"] > 0.35 and 3 <= m["tremolo_hz"] <= 10 else ""
        print(f"{Path(f).name}: beat={m['tremolo_hz']}Hz  depth={m['depth']}  {flag}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
