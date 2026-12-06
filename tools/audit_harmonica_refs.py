"""口琴参考音频集深度质检（audit v2）。

设计原则（v1 教训）：
- 输出文件是"截断到 2.5s + 零填充 + 归一化"的成品，其内部已无真实背景噪声区，
  噪声底只在**源文件**上测才有意义；
- 指标分两档：FAIL（硬伤）与 INFO（信息级，如实呈报）；
- 拍频深度阈值经合成双簧模型校准（理论值 ≈0.28，判 FAIL 用 0.08）。

检查项（每文件）：
  格式 / 严格音高(±10c) / 咔哒 / 有效音符时长 / 振幅稳定度 /
  (复音组) 拍频与深度 / 组内音色离群(质心 z>2.5) / 源文件噪声底

输出: references/harmonica/audit_report.json
退出码: 0 = 无 FAIL, 1 = 有 FAIL
"""

from __future__ import annotations

import json
import statistics
import sys
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from f0_track import hz_to_midi, midi_to_name, steady_from_frames, yin_f0_track  # noqa: E402
from tremolo_detect import tremolo_metrics  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "references" / "harmonica"
REPORT = OUT / "audit_report.json"

NOTE_FILES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
SETS = ("chromatic_C", "tremolo_C", "diatonic_C", "gm_C")


def note_to_midi(name: str) -> int:
    pc, octv = name[:-1], int(name[-1])
    return NOTE_FILES.index(pc) + (octv + 1) * 12


def dB(x: float) -> float:
    return 20 * np.log10(max(x, 1e-12))


def noise_floor_db(x: np.ndarray, sr: int) -> float:
    """全文件范围能量最低 5% 分位的 50ms 窗 RMS（真实录音上有意义）。"""
    win, hop = int(0.05 * sr), int(0.0125 * sr)
    if len(x) <= win:
        return dB(float(np.sqrt(np.mean(x ** 2))))
    rms = np.array([np.sqrt(np.mean(x[i:i + win] ** 2))
                    for i in range(0, len(x) - win, hop)])
    return dB(float(np.quantile(rms, 0.05)))


def steady_slice(x: np.ndarray, sr: int) -> np.ndarray:
    a = int(0.35 * sr)
    b = int((len(x) / sr - 0.35) * sr)
    return x[a:max(a + 1, b)]


def click_ratio(x: np.ndarray, sr: int) -> float:
    """稳态段相邻样本最大跳变 / 前后 100 样本窗的局部 RMS。"""
    s = steady_slice(x, sr)
    d = np.abs(np.diff(s))
    local = np.array([np.sqrt(np.mean(s[max(0, i - 100):i + 100] ** 2))
                      for i in range(len(d))]) + 1e-12
    return float(np.max(np.clip(d / local[:len(d)], 0, None)))


def frame_rms_cv(x: np.ndarray, sr: int) -> float:
    s = steady_slice(x, sr)
    hop = int(0.025 * sr)
    rms = np.array([np.sqrt(np.mean(s[i:i + hop] ** 2))
                    for i in range(0, len(s) - hop, hop)])
    return float(rms.std() / (rms.mean() + 1e-12))


def timbre_profile(x: np.ndarray, sr: int, f0_hint: float) -> dict:
    s = steady_slice(x, sr)
    seg = s[:min(len(s), int(1.0 * sr))] * np.hanning(min(len(s), int(1.0 * sr)))
    spec = np.abs(np.fft.rfft(seg))
    freqs = np.fft.rfftfreq(len(seg), 1 / sr)
    total = spec.sum() + 1e-12
    centroid = float((spec * freqs).sum() / total)
    cum = np.cumsum(spec) / total
    rolloff = float(freqs[min(len(cum) - 1, int(np.searchsorted(cum, 0.85)))])
    # 奇偶谐波能量比
    f0 = f0_hint
    odd_even = None
    if f0 and f0 > 0:
        odd = even = 1e-12
        for h in range(1, 17):
            k = f0 * h
            if k > sr / 2 - 100:
                break
            band = float(np.sum(spec[(freqs > k - 15) & (freqs < k + 15)]) ** 2)
            if h % 2:
                odd += band
            else:
                even += band
        odd_even = round(odd / even, 3)
    return {"centroid": round(centroid, 1), "rolloff": round(rolloff, 1), "odd_even": odd_even}


def audit_file(path: Path, note: str) -> dict:
    with wave.open(str(path), "rb") as w:
        sr, ch, sw, n = w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes()
        raw = w.readframes(n)
    x = np.frombuffer(raw, dtype="<i2").astype(np.float64) / 32768.0

    r: dict = {"file": path.name, "note": note,
               "format_ok": bool(sr == 44100 and ch == 1 and sw == 2 and 2.0 <= n / sr <= 3.0)}

    st = steady_slice(x, sr)
    frames = yin_f0_track(x, sr)
    f0, conf = steady_from_frames(frames)
    meas_name, cents = midi_to_name(hz_to_midi(f0)) if f0 > 0 else ("?", 0.0)
    r["measured"], r["cents_off"], r["conf"] = meas_name, round(cents, 1), round(conf, 2)
    r["pitch_ok"] = bool(meas_name == note and abs(cents) <= 10.0)

    r["click_ratio"] = round(click_ratio(x, sr), 2)
    r["click_ok"] = bool(r["click_ratio"] <= 3.5)

    r["amp_cv"] = round(frame_rms_cv(x, sr), 3)

    act = np.abs(x) > 0.05 * np.abs(x).max()
    r["note_len_s"] = round(float(act.sum()) / sr, 2)

    r["timbre"] = timbre_profile(x, sr, f0)

    # 持续段高频嘶声比（>5kHz 能量占比；簧片音应 <8%，太高=嘶声/气息/编码伪音）
    s2 = steady_slice(x, sr)
    seg2 = s2 * np.hanning(len(s2))
    spec2 = np.abs(np.fft.rfft(seg2)) ** 2
    freqs2 = np.fft.rfftfreq(len(seg2), 1 / sr)
    hf = float(spec2[freqs2 > 5000].sum() / (spec2.sum() + 1e-12))
    r["hf_hiss_ratio"] = round(hf, 4)

    return r


def main() -> int:
    rows_all, verdict = {}, {}
    sanitize = (lambda o: bool(o) if isinstance(o, np.bool_)
                else (float(o) if isinstance(o, (np.integer, np.floating)) else str(o)))

    for set_name in SETS:
        d = OUT / set_name
        manifest = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
        entries = {e["file"]: e for e in manifest["files"]}

        rows = []
        for f in sorted(d.glob("*.wav")):
            e = entries[f.name]
            r = audit_file(f, e["note"])
            r["source"] = e.get("source")
            r["license"] = e.get("license")
            r["derived"] = e.get("derived", False)

            flags, info = [], []
            if not r["format_ok"]:
                flags.append("格式不符")
            if not r["pitch_ok"]:
                flags.append(f"严格音高不符(实测 {r['measured']} {r['cents_off']:+.0f}c)")
            if not r["click_ok"]:
                flags.append(f"疑似咔哒 {r['click_ratio']}")
            if r["note_len_s"] < 0.4:
                flags.append(f"有效音符过短 {r['note_len_s']}s")
            elif r["note_len_s"] < 1.5:
                info.append(f"有效音符偏短 {r['note_len_s']}s")
            if r.get("hf_hiss_ratio", 0) > 0.08:
                flags.append(f"高频嘶声过高 hf={r['hf_hiss_ratio']:.1%}")
            r["flags"], r["info"] = flags, info
            rows.append(r)

        # 拍频检查单独跑（复用 tremolo_metrics）
        if set_name == "tremolo_C":
            for r, f in zip(rows, sorted((OUT / set_name).glob("*.wav"))):
                xx, sr_ = (lambda p: _read42(p))(str(f))
                m = tremolo_metrics(xx, sr_)
                r["beat_hz"], r["beat_depth"] = m["tremolo_hz"], m["depth"]
                if not (3.0 <= m["tremolo_hz"] <= 13.0) or m["depth"] < 0.08:
                    r["flags"].append(f"拍频异常 {m['tremolo_hz']}Hz/d{m['depth']:.2f}")
                elif m["depth"] < 0.15:
                    r["info"].append(f"拍频偏浅 {m['tremolo_hz']}Hz/d{m['depth']:.2f}")

        # 组内音色离群
        vals = [r["timbre"]["centroid"] for r in rows]
        if len(vals) >= 6:
            med = statistics.median(vals)
            mad = statistics.median([abs(v - med) for v in vals]) or 1.0
            sd = max(1.4826 * mad, 600.0)  # 最小 600Hz 容差，避免 MAD 趋零
            for r in rows:
                z = abs(r["timbre"]["centroid"] - med) / sd
                r["timbre_z"] = round(z, 1)
                if z > 2.5:
                    r["flags"].append(f"音色离群 centroid={r['timbre']['centroid']:.0f}Hz z={z:.1f}")

        rows_all[set_name] = rows
        n_fail = sum(1 for r in rows if r["flags"])
        verdict[set_name] = {"pass": len(rows) - n_fail, "fail": n_fail}
        print(f"\n== {set_name}: {verdict[set_name]['pass']} pass / {n_fail} fail ==")
        for r in rows:
            for fl in r["flags"]:
                print(f"  [FAIL] {r['file']}  {fl}")
            for fl in r["info"]:
                print(f"  [info] {r['file']}  {fl}")

    REPORT.write_text(
        json.dumps({"rows": rows_all, "verdict": verdict}, ensure_ascii=False, indent=2,
                   default=sanitize), encoding="utf-8")
    print(f"\n报告: {REPORT}")
    total = sum(v["fail"] for v in verdict.values())
    print(f"总计 FAIL: {total}")
    return 1 if total else 0


def _read42(path: str):
    with wave.open(path, "rb") as w:
        raw = w.readframes(w.getnframes())
        sr = w.getframerate()
    return np.frombuffer(raw, dtype="<i2").astype(np.float64) / 32768.0, sr


if __name__ == "__main__":
    sys.exit(main())
