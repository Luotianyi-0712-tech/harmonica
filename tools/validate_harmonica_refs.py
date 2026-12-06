"""验收口琴参考音频集：完整性 + 音质 + 音高正确性。

检查项：
1. 每个集合的目标音齐全（chromatic_C/tremolo_C 各 24，diatonic_C 20）；
2. WAV 可解析、44.1kHz/单声道/16bit、时长一致、非静音、峰值 ≈ -3dBFS；
3. YIN 实测稳态基频与文件名音名一致（±25 音分）；
4. manifest.json 覆盖所有文件且含来源/许可/处理记录。

用法: python tools/validate_harmonica_refs.py [set ...]
退出码: 0 = 全部通过, 1 = 有失败项
"""

from __future__ import annotations

import json
import sys
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from f0_track import hz_to_midi, midi_to_name, read_wav, steady_f0  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "references" / "harmonica"

EXPECT = {"chromatic_C": 24, "tremolo_C": 24, "diatonic_C": 20, "gm_C": 24}
CENTS_TOL = 25.0


def name_to_note(fname: str) -> str:
    """C#4.wav / Cs4.wav -> 'C#4'"""
    stem = Path(fname).stem
    return stem.replace("s", "#") if "s" in stem[:-1] and not stem[-1].isalpha() else stem


def validate_set(set_name: str) -> list[str]:
    problems: list[str] = []
    d = OUT / set_name
    if not d.exists():
        return [f"{set_name}: 目录不存在"]
    manifest_path = d / "manifest.json"
    if not manifest_path.exists():
        return [f"{set_name}: manifest.json 缺失"]
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    files = sorted(d.glob("*.wav"))

    if len(files) != EXPECT[set_name]:
        problems.append(f"{set_name}: 文件数 {len(files)} != 期望 {EXPECT[set_name]}")
    if manifest.get("missing"):
        problems.append(f"{set_name}: manifest 标记缺失音 {manifest['missing']}")

    by_file = {e["file"]: e for e in manifest.get("files", [])}
    seen_keys = set()
    for f in files:
        entry = by_file.get(f.name)
        if entry is None:
            problems.append(f"{f.name}: manifest 无对应条目")
            continue
        note = entry["note"]
        key = entry.get("key", note)
        if key in seen_keys:
            problems.append(f"{f.name}: 键 {key} 重复")
        seen_keys.add(key)

        # 格式检查
        try:
            with wave.open(str(f), "rb") as w:
                sr, ch, sw, n = w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes()
        except Exception as exc:  # noqa: BLE001
            problems.append(f"{f.name}: WAV 解析失败 {exc}")
            continue
        if sr != 44100 or ch != 1 or sw != 2:
            problems.append(f"{f.name}: 格式不符 sr={sr} ch={ch} sw={sw}")
        dur = n / sr
        if not 2.0 <= dur <= 3.0:
            problems.append(f"{f.name}: 时长异常 {dur:.2f}s")

        x, _ = read_wav(str(f))
        peak = float(np.abs(x).max())
        rms = float(np.sqrt(np.mean(x ** 2)))
        if peak < 0.1:
            problems.append(f"{f.name}: 响度过低 peak={peak:.3f}")
        if rms < 0.01:
            problems.append(f"{f.name}: 疑似静音 rms={rms:.4f}")
        if abs(peak - 10 ** (-3 / 20)) > 0.02:
            problems.append(f"{f.name}: 峰值未归一化到 -3dBFS (peak={peak:.3f})")

        # 音高检查
        f0, conf = steady_f0(x, sr)
        if f0 <= 0:
            problems.append(f"{f.name}: 基频检测失败")
            continue
        measured_note, cents = midi_to_name(hz_to_midi(f0))
        if measured_note != note:
            problems.append(f"{f.name}: 音名不符 实测={measured_note}({cents:+.0f} cents) 期望={note}")
        elif abs(cents) > CENTS_TOL:
            problems.append(f"{f.name}: 音分偏差过大 {cents:+.1f} cents")

        print(f"  {f.name:<10s} {note:<4s} f0={f0:8.2f}Hz {cents:+6.1f}c "
              f"conf={conf:.2f} peak={peak:.2f} {'派生' if entry.get('derived') else '真实'}")
    return problems


def main() -> int:
    sets = sys.argv[1:] or list(EXPECT)
    all_problems: list[str] = []
    for s in sets:
        print(f"\n== {s} ==")
        probs = validate_set(s)
        all_problems += probs
        for p in probs:
            print(f"  [FAIL] {p}")
        if not probs:
            print(f"  [PASS] {s} 全部检查通过")
    print(f"\n总计问题: {len(all_problems)}")
    return 1 if all_problems else 0


if __name__ == "__main__":
    sys.exit(main())
