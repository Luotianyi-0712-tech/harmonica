#!/usr/bin/env python3
"""Offline benchmark for the OMR melody-voice selector (P0).

Recomputes the five-score benchmark from the result JSON/MusicXML already saved
in ``/home/luo/dsh/tmp/omr-bench`` — **no homr/oemer run**. For each score it
compares the old "most notes" default with
``engine.omr.voice_select.select_melody_voice`` and reports strict note F1
against the ground truth used in
``research/harp-omr-voice-guitar-2026-11-15.md``:

* yuejin / cwmrhondda: OMR top-staff skyline (visually confirmed);
* GoodKingWenceslas / Leoni / Easter: Mutopia MIDI (independent).

Usage::

    python3 tools/bench_omr_voice.py                 # offline, 5 scores
    python3 tools/bench_omr_voice.py --live          # + live yuejin analyze()
    python3 tools/bench_omr_voice.py --bench-dir ... --out ...

Exit code 0 only when O1/O2/O3 pass.  ``--live`` is a convenience for a dev
machine with the OMR service/engine installed; it is not part of the offline
gate. On a loaded box homr can exceed its default 180 s budget: run live with
``HOMR_TIMEOUT=600``.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.omr_service import _score_from_payload, _score_payload, analyze  # noqa: E402
from engine.melody import extract_melody  # noqa: E402
from engine.omr.voice_select import parse_voice_name  # noqa: E402
from engine.parsing.midi import parse as parse_midi  # noqa: E402

DEFAULT_BENCH = Path("/home/luo/dsh/tmp/omr-bench")
DEFAULT_OUT = Path("/home/luo/dsh/tmp/omr-p0/bench_omr_voice.json")

# name, result json, ground-truth spec, expected selected voice name
EXAMPLES = [
    ("yuejin", "yuejin.result.json", "top_staff", "Piano.1"),
    ("cwmrhondda", "cwmrhondda_p2.result.json", "top_staff", "Piano.1"),
    ("GoodKingWenceslas", "GoodKingWenceslas.result.json", "midi_rh_skyline", "Piano.1"),
    ("Leoni", "Leoni.result.json", "midi_track_skyline:top:sop", "Piano.1"),
    ("Easter", "Easter.result.json", "midi_track:a:", "Piano.1"),
]

PART_RE = re.compile(
    r'<score-part id="[^"]+">\s*<part-name>([^<]*)</part-name>')


def _load_result(bench: Path, name: str) -> dict:
    path = bench / name
    if not path.exists():
        raise SystemExit(f"missing benchmark result: {path}")
    return json.loads(path.read_text(encoding="utf-8"))["result"]


def _part_order(result: dict) -> dict[str, int]:
    xml = result.get("omr", {}).get("musicxml", "")
    return {m.group(1).strip(): i
            for i, m in enumerate(PART_RE.finditer(xml))}


def _skyline(notes: list) -> list[dict]:
    """Keep the highest pitch per onset (matches extract_melody's top rule)."""
    groups: dict[float, dict] = {}
    for note in notes:
        midi = note["midi"] if isinstance(note, dict) else note.midi
        start = note["start"] if isinstance(note, dict) else note.start
        key = round(round(start / 0.05) * 0.05, 4)
        if key not in groups or midi > groups[key]["midi"]:
            groups[key] = {"midi": midi, "start": start}
    return sorted(groups.values(), key=lambda n: (n["start"], n["midi"]))


def _top_staff_notes(result: dict, score) -> list[dict]:
    order = _part_order(result)
    notes: list[dict] = []
    for voice in score.voices:
        parsed = parse_voice_name(voice.name)
        if parsed is None:
            continue
        part, staff = parsed
        if order.get(part, 99) == 0 and staff == 1:
            notes.extend({"midi": n.midi, "start": n.start}
                         for n in voice.notes if not n.is_rest)
    return _skyline(notes)


def _midi_notes(bench: Path, example: str, spec: str) -> list[dict]:
    midi_path = bench / "src" / f"{example}.mid"
    if not midi_path.exists():
        raise SystemExit(f"missing MIDI ground truth: {midi_path}")
    score = parse_midi(midi_path.read_bytes())
    if spec == "midi_rh_skyline":
        notes = [{"midi": n.midi, "start": n.start}
                 for n in score.voices[0].notes if not n.is_rest]
        return _skyline(notes)
    kind, track = spec.split(":", 1)
    for voice in score.voices:
        if voice.name == track:
            notes = [{"midi": n.midi, "start": n.start}
                     for n in voice.notes if not n.is_rest]
            return _skyline(notes) if kind == "midi_track_skyline" else notes
    raise SystemExit(f"MIDI track {track!r} not found in {midi_path}")


def _match(sel: list[dict], gt: list[dict], tol: float = 0.3,
           shift: float = 0.0) -> dict:
    sel = sorted(sel, key=lambda n: n["start"])
    used = [False] * len(sel)
    tp = 0
    for target in gt:
        best = None
        best_dt = 1e9
        for j, candidate in enumerate(sel):
            if used[j] or candidate["midi"] != target["midi"]:
                continue
            dt = abs(candidate["start"] - (target["start"] + shift))
            if dt <= tol and dt < best_dt:
                best, best_dt = j, dt
        if best is not None:
            used[best] = True
            tp += 1
    fp = sum(1 for j in range(len(sel)) if not used[j])
    fn = len(gt) - tp
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"tp": tp, "fp": fp, "fn": fn,
            "precision": round(precision, 3), "recall": round(recall, 3),
            "f1": round(f1, 3)}


def _best_shift(sel: list[dict], gt: list[dict], tol: float = 0.3) -> float:
    best_shift, best_f1 = 0.0, -1.0
    for step in range(-8, 9):
        shift = step * 0.25
        f1 = _match(sel, gt, tol=tol, shift=shift)["f1"]
        if f1 > best_f1 + 1e-9 or (abs(f1 - best_f1) <= 1e-9
                                   and abs(shift) < abs(best_shift)):
            best_shift, best_f1 = shift, f1
    return best_shift


def _melody(score, index: int) -> list[dict]:
    notes, _ = extract_melody(score, index)
    return [{"midi": n.midi, "start": n.start}
            for n in notes if not n.is_rest]


def _mean(notes: list[dict]) -> float:
    return round(sum(n["midi"] for n in notes) / len(notes), 2) if notes else 0.0


def run_offline(bench: Path) -> dict:
    rows = []
    for example, filename, gt_spec, expected in EXAMPLES:
        result = _load_result(bench, filename)
        score = _score_from_payload(result)
        if gt_spec == "top_staff":
            gt = _top_staff_notes(result, score)
            gt_label = "OMR top-staff skyline"
        else:
            gt = _midi_notes(bench, example, gt_spec)
            gt_label = f"MIDI {gt_spec}"

        # old behaviour: most notes, no staff grouping/merge
        old_score = _score_from_payload(result)
        old_index = max(range(len(old_score.voices)),
                        key=lambda i: len(old_score.voices[i].notes))
        old_notes = _melody(old_score, old_index)
        old_shift = _best_shift(old_notes, gt)
        old_f1 = _match(old_notes, gt, shift=old_shift)

        # new behaviour: exactly what _score_payload does for an OMR payload
        # (auto selection + top-staff merge + extract_melody).
        new_score = _score_from_payload(result)
        payload = _score_payload(new_score, engine="homr", notation="staff",
                                 page=1, pages=1, warnings=[], partial=False)
        new_index = payload["chosen_voice"]
        new_notes = [{"midi": n["midi"], "start": n["start"]}
                     for n in payload["melody"] if not n.get("is_rest")]
        new_shift = _best_shift(new_notes, gt)
        new_f1 = _match(new_notes, gt, shift=new_shift)
        rows.append({
            "example": example,
            "voices": len(new_score.voices),
            "old_voice": old_score.voices[old_index].name,
            "old_index": old_index,
            "old_notes": len(old_notes),
            "old_f1": old_f1["f1"],
            "new_voice": new_score.voices[new_index].name,
            "new_index": new_index,
            "new_notes": len(new_notes),
            "new_f1": new_f1["f1"],
            "new_mean_pitch": _mean(new_notes),
            "new_shift": new_shift,
            "gt": gt_label,
            "gt_notes": len(gt),
            "expected_voice": expected,
        })

    strict = [row for row in rows if row["new_f1"] >= 0.8]
    mean_f1 = round(sum(row["new_f1"] for row in rows) / len(rows), 3)
    easter = next(row for row in rows if row["example"] == "Easter")
    yuejin = next(row for row in rows if row["example"] == "yuejin")
    o1 = all(row["new_voice"] == row["expected_voice"] for row in rows)
    o2 = (len(strict) >= 4 and mean_f1 >= 0.90
          and easter["new_f1"] >= 0.50)
    o3 = (yuejin["new_voice"] == "Piano.1"
          and yuejin["new_mean_pitch"] >= 70
          and yuejin["new_voice"] != "Voice.1")
    return {
        "schema": "harp-omr-voice-bench/v1",
        "rows": rows,
        "summary": {
            "strict_ok": len(strict),
            "mean_f1": mean_f1,
            "easter_f1": easter["new_f1"],
            "o1_selection_5_of_5": o1,
            "o2_f1_gate": o2,
            "o3_yuejin": o3,
            "pass": bool(o1 and o2 and o3),
        },
    }


def print_table(report: dict) -> None:
    print("| 谱例 | 旧默认（最多音） | 旧 F1 | 新选中 | 新 F1 | 新 melody 均音高 | GT |")
    print("|---|---|---|---|---|---|---|")
    for row in report["rows"]:
        print(f"| {row['example']} | {row['old_voice']} ({row['old_notes']} 音) | "
              f"{row['old_f1']:.3f} | {row['new_voice']} ({row['new_notes']} 音) | "
              f"{row['new_f1']:.3f} | {row['new_mean_pitch']} | "
              f"{row['gt']} ({row['gt_notes']} 音) |")
    s = report["summary"]
    print(f"\nO1 选声部 5/5: {s['o1_selection_5_of_5']}")
    print(f"O2 严格 F1: {s['strict_ok']}/5 >= 0.8, 平均 {s['mean_f1']} >= 0.90, "
          f"Easter {s['easter_f1']} >= 0.50: {s['o2_f1_gate']}")
    print(f"O3 yuejin: {s['o3_yuejin']}")
    print(f"PASS: {s['pass']}")


def run_live(bench: Path) -> int:
    image = bench / "yuejin.png"
    if not image.exists():
        print(f"live: missing {image}", file=sys.stderr)
        return 2
    print(f"live: analyze({image.name}) ...", flush=True)
    try:
        payload = analyze(image.read_bytes(), image.name, use_cache=True)
    except Exception as exc:  # noqa: BLE001 - live entry is a diagnostic
        print(f"live: analyze failed: {type(exc).__name__}: {exc}",
              file=sys.stderr)
        return 2
    chosen = payload.get("chosen_voice")
    voices = (payload.get("score") or {}).get("voices") or []
    name = voices[chosen]["name"] if chosen is not None and 0 <= chosen < len(voices) else "?"
    melody = [n["midi"] for n in payload.get("melody") or []]
    mean = round(sum(melody) / len(melody), 2) if melody else 0.0
    print(f"live: chosen_voice={chosen} name={name} melody_mean={mean} "
          f"notes={len(melody)}")
    ok = name == "Piano.1" and mean >= 70
    print(f"live O3: {ok}")
    return 0 if ok else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bench-dir", type=Path, default=DEFAULT_BENCH)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--live", action="store_true",
                        help="also run live yuejin through analyze() (slow)")
    args = parser.parse_args()

    report = run_offline(args.bench_dir)
    print_table(report)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=1),
                        encoding="utf-8")
    print(f"\nsaved {args.out}")

    live_rc = 0
    if args.live:
        live_rc = run_live(args.bench_dir)
    return 0 if report["summary"]["pass"] and live_rc == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
