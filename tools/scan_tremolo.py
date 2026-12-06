"""批量跑 tremolo_detect，找出口琴素材里的复音（tremolo）录音。

用法: python tools/scan_tremolo.py <dir> [dir2 ...]
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from f0_track import read_wav  # noqa: E402
from tremolo_detect import tremolo_metrics  # noqa: E402


def main() -> int:
    rows = []
    for d in sys.argv[1:]:
        for f in sorted(Path(d).rglob("*.wav")):
            try:
                x, sr = read_wav(str(f))
                m = tremolo_metrics(x, sr)
            except Exception as exc:  # noqa: BLE001
                print(f"{f.name}: ERROR {exc}", flush=True)
                continue
            rows.append((m["depth"], m["tremolo_hz"], f))
            print(f"{m['depth']:6.3f}  {m['tremolo_hz']:5.2f}Hz  {f.name}", flush=True)
    rows.sort(reverse=True)
    print("\n=== 拍频最深 Top10 ===")
    for depth, hz, f in rows[:10]:
        print(f"{depth:6.3f}  {hz:5.2f}Hz  {f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
