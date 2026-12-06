"""把半音阶音阶录音（freesound 111385/111384）切分成逐音候选。

快速音阶琶音逐帧 YIN 分段 -> 每个音符段输出一个短 WAV（前后加 5ms 防咔哒淡变），
文件名 = 音名@序号.wav，供 build_harmonica_refs.py 作为真实半音阶口琴候选。

用法: python tools/slice_chromatic_scale.py <in.wav> <out_dir>
"""

from __future__ import annotations

import sys
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from f0_track import hz_to_midi, midi_to_name, read_wav, segment_notes, yin_f0_track  # noqa: E402

FADE = 300  # 样本


def main() -> int:
    src, out_dir = Path(sys.argv[1]), Path(sys.argv[2])
    out_dir.mkdir(parents=True, exist_ok=True)
    x, sr = read_wav(str(src))
    frames = yin_f0_track(x, sr, frame=1024, hop=128)  # 快速音阶需要更细的帧
    segs = segment_notes(frames, sr, min_dur=0.06, semitone_jump=0.65)
    print(f"{src.name}: {len(segs)} 段")
    n_done = 0
    for s in segs:
        if s["conf"] < 0.7:
            continue
        a = max(0, int((s["start"] - 0.01) * sr))
        b = min(len(x), int((s["end"] + 0.06) * sr))  # 只保留极小尾巴，防止把下一音卷进来
        seg = x[a:b].copy()
        if len(seg) < 0.12 * sr:
            continue
        seg[:FADE] *= np.linspace(0, 1, FADE)
        seg[-FADE:] *= np.linspace(1, 0, FADE)
        name = Path(s["note"].replace("#", "s") + f"@{n_done:02d}.wav")
        with wave.open(str(out_dir / name), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(sr)
            w.writeframes((np.clip(seg, -1, 1) * 32767).astype("<i2").tobytes())
        n_done += 1
        print(f"  {name.name}  {s['start']:.2f}-{s['end']:.2f}s  {s['note']} ({s['cents']:+.1f}c conf={s['conf']:.2f})")
    print(f"共 {n_done} 片")
    return 0


if __name__ == "__main__":
    sys.exit(main())
