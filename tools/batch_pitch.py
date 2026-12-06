"""批量分析目录下 WAV 的基频/音名，产出 JSON 定音表。

用法: python tools/batch_pitch.py <in_dir> <out.json> [--pattern "*.wav"]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from f0_track import hz_to_midi, midi_to_name, read_wav, segment_notes, steady_f0, yin_f0_track


def analyze(path: Path) -> dict:
    t0 = time.time()
    x, sr = read_wav(str(path))
    frames = yin_f0_track(x, sr)
    notes = segment_notes(frames, sr)
    entry: dict = {
        "file": path.name,
        "duration": round(len(x) / sr, 2),
        "n_segments": len(notes),
        "seconds_cost": round(time.time() - t0, 2),
    }
    if len(notes) <= 2:
        f0, conf = steady_f0(x, sr)
        if f0 > 0:
            name, cents = midi_to_name(hz_to_midi(f0))
            entry.update({"f0": round(f0, 2), "note": name,
                          "cents": round(cents, 1), "conf": round(conf, 2),
                          "mode": "single"})
    if "mode" not in entry:
        entry["mode"] = "phrase"
        entry["notes"] = notes
    return entry


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("in_dir")
    ap.add_argument("out")
    ap.add_argument("--pattern", default="*.wav")
    args = ap.parse_args()

    files = sorted(Path(args.in_dir).glob(args.pattern))
    print(f"{len(files)} 个文件", flush=True)
    results = []
    for i, f in enumerate(files, 1):
        try:
            e = analyze(f)
        except Exception as exc:  # noqa: BLE001
            e = {"file": f.name, "error": str(exc)}
        results.append(e)
        summary = e.get("note") or (e.get("notes") or [{}])[0].get("note", "-")
        print(f"[{i}/{len(files)}] {f.name}: {e.get('mode', 'err')} "
              f"{summary} segs={e.get('n_segments')}", flush=True)
        Path(args.out).write_text(json.dumps(results, ensure_ascii=False, indent=2),
                                  encoding="utf-8")
    print("done", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
