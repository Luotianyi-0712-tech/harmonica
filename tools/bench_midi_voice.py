#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Benchmark MIDI melody-voice selection against the 9-file ground truth.

Usage (repo root, project venv)::

    .venv/bin/python tools/bench_midi_voice.py            # table + tmp/midi-p0/out/bench.json
    .venv/bin/python tools/bench_midi_voice.py --json -   # table + JSON on stdout

Data source order: ``--midi-dir`` -> ``library.db`` (opened with SQLite's
``immutable=1`` URI, so nothing is written) -> ``tmp/midi-bench/midi``.
The tool is offline and read-only: it never touches the service, the library or
the repo's product code.

Acceptance mapping (docs/v3/p0-plan.md §2.1):
  M1  all 8 GT cases: voice correct and pc-F1 >= 0.85
  M2  concert Band: Flute 1/Clarinet 3/Trumpet 2 and melody mean pitch 65-77
  M3  local NG4YU: Strings and tune_block >= 15/19
  M4  the other 6 cases: pc-F1 must not drop by more than 0.02 vs baseline
  M7  pick time: 20 voices < 50 ms, 60 voices stays bounded
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sqlite3
import statistics
import sys
import time
from difflib import SequenceMatcher

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.melody import extract_melody, pick_melody_voice  # noqa: E402
from engine.model import Note, Score, Voice  # noqa: E402
from engine.parsing import parse_input  # noqa: E402

LIBRARY_DB = pathlib.Path("/home/luo/harp-tab-data/library.db")
TMP_MIDI = pathlib.Path("/home/luo/dsh/tmp/midi-bench/midi")
DEFAULT_JSON = pathlib.Path("/home/luo/dsh/tmp/midi-p0/out/bench.json")
FALLBACK_JSON = ROOT / "tmp" / "midi-p0" / "out" / "bench.json"

# --------------------------------------------------------------------------
# Ground truth (see research/harp-midi-melody-separation-2026-11-15.md §2.1)
# --------------------------------------------------------------------------
CASES = [
    {
        "key": "concert_band",
        "title": "Never Gonna Give You Up (concert Band)",
        "piece_id": "pdmx:QmaGRjp42GG3opDv5K9aTpZoWKVryF9b8Xoh5pTH9CjAxh",
        "gt_track": "Flute 1",
        "accepted": ["Flute 1", "B♭ Clarinet 3", "B♭ Trumpet 2",
                     "Baritone Saxophone", "Trombone 2"],
        "note_rule": "notes",
        "baseline_pc_f1": 0.160,
        "tune": True,
    },
    {
        "key": "melodica_duet",
        "title": "Never Gonna Give You Up - Melodica Duet",
        "piece_id": "pdmx:QmP2mnMSWv5fzYySDtN2HLuPP4KydregSScys8qWMxg91i",
        "gt_track": "Piano",
        "gt_occurrence": 0,
        "accepted": ["Piano"],
        "note_rule": "top",
        "baseline_pc_f1": 1.000,
        "tune": True,
    },
    {
        "key": "local_ng4yu",
        "title": "Never gonna give you up (local-midi backing)",
        "piece_id": "local-midi:bc49bbc14fa90bd5",
        "gt_track": "Strings",
        "accepted": ["Strings"],
        "note_rule": "top",
        "baseline_pc_f1": 0.031,
        "tune": True,
    },
    {
        "key": "twinkle_trad",
        "title": "Twinkle Twinkle Little Star (string quartet)",
        "piece_id": "pdmx:QmbuyJLkcysNDUuBUXVBVt9WxVZcjGcEj1xZkWo7mc4oSx",
        "gt_track": "Viola",
        "accepted": ["Viola", "Violin I"],
        "note_rule": "notes",
        "baseline_pc_f1": 1.000,
        "tune": False,
    },
    {
        "key": "twinkle_eyob",
        "title": "Twinkle Twinkle Little Star (with accompaniment)",
        "piece_id": "pdmx:Qmf2X8LVw3YehNFugmUa433puEX6PDs2DLGrHHp7EEBj1y",
        "gt_track": "Piano",
        "gt_occurrence": 0,
        "accepted": ["Piano"],
        "note_rule": "notes",
        "baseline_pc_f1": 1.000,
        "tune": False,
    },
    {
        "key": "pop909_001",
        "title": "123我爱你 (POP909)",
        "piece_id": "pop909:001",
        "gt_track": "MELODY",
        "accepted": ["MELODY"],
        "note_rule": "notes",
        "baseline_pc_f1": 1.000,
        "tune": False,
    },
    {
        "key": "satb_steel",
        "title": "Never Gonna Give You Up (steel-drum SATB)",
        "piece_id": "pdmx:QmYTot7a6zhDVHhpuEZERNDhY9eWyRi85aJ4ZzEjucdm1y",
        "gt_track": "Soprano Steel Drums",
        "accepted": ["Soprano Steel Drums"],
        "note_rule": "top",
        "baseline_pc_f1": 1.000,
        "tune": True,
    },
    {
        "key": "satb_bass",
        "title": "Never Gonna Give You Up (Soprano/Alto/Bass)",
        "piece_id": "pdmx:QmRLnGjCjBayv5QgNgv2VXqvMe5FiPxmPm3CUKahfjzRVt",
        "gt_track": "Soprano",
        "accepted": ["Soprano"],
        "note_rule": "notes",
        "baseline_pc_f1": 1.000,
        "tune": True,
    },
    {
        "key": "daoxiang",
        "title": "稻香 (2-track piano MIDI, diagnostic only)",
        "piece_id": "local-midi:fa78cdb83814b516",
        "gt_track": "Piano",
        "gt_occurrence": 0,
        "accepted": ["Piano"],
        "note_rule": "top",
        "baseline_pc_f1": 1.000,
        "tune": False,
        "diagnostic": True,
    },
]
SCORED = [c for c in CASES if not c.get("diagnostic")]
TOL = 0.05  # quarter-note onset tolerance

CANON_TUNE = [70, 72, 65, 72, 74, 77, 75, 74, 70, 72, 65, 70, 72, 65, 72, 74, 77, 75, 74, 70]
CANON_IV = [b - a for a, b in zip(CANON_TUNE, CANON_TUNE[1:])]


# --------------------------------------------------------------------------
# data loading
# --------------------------------------------------------------------------
def load_from_library(piece_id: str) -> bytes | None:
    if not LIBRARY_DB.exists():
        return None
    con = sqlite3.connect(f"file:{LIBRARY_DB}?immutable=1", uri=True, timeout=30)
    try:
        row = con.execute("SELECT data FROM files WHERE piece_id=? AND format='midi'",
                          (piece_id,)).fetchone()
    finally:
        con.close()
    return row[0] if row else None


def load_case_bytes(case: dict, midi_dir: pathlib.Path | None) -> bytes | None:
    if midi_dir is not None:
        p = midi_dir / f"{case['key']}.mid"
        if p.exists():
            return p.read_bytes()
    data = load_from_library(case["piece_id"])
    if data is not None:
        return data
    if TMP_MIDI.exists():
        p = TMP_MIDI / f"{case['key']}.mid"
        if p.exists():
            return p.read_bytes()
    return None


# --------------------------------------------------------------------------
# metrics
# --------------------------------------------------------------------------
def top_line(notes):
    best = {}
    for n in notes:
        if n.is_rest:
            continue
        key = round(n.start, 6)
        cur = best.get(key)
        if cur is None or n.midi > cur.midi:
            best[key] = n
    return [best[k] for k in sorted(best)]


def reference_line(case: dict, score: Score):
    wanted = [i for i, v in enumerate(score.voices) if v.name == case["gt_track"]]
    if not wanted:
        return None, None
    idx = wanted[case.get("gt_occurrence", 0)]
    voice = score.voices[idx]
    line = top_line(voice.notes) if case["note_rule"] == "top" else \
        sorted([n for n in voice.notes if not n.is_rest], key=lambda n: (n.start, n.midi))
    return idx, line


def _match(out, ref, key):
    buckets: dict[int, list[int]] = {}
    for i, n in enumerate(out):
        buckets.setdefault(round(n.start / TOL), []).append(i)
    used = [False] * len(out)
    pairs = 0
    for r in ref:
        base = round(r.start / TOL)
        best = None
        for b in (base - 1, base, base + 1):
            for oi in buckets.get(b, ()):
                if used[oi]:
                    continue
                o = out[oi]
                if abs(o.start - r.start) > TOL or key(o.midi) != key(r.midi):
                    continue
                if best is None or abs(o.start - r.start) < abs(out[best].start - r.start):
                    best = oi
        if best is not None:
            used[best] = True
            pairs += 1
    return pairs


def evaluate(melody, ref) -> dict:
    melody = sorted(melody, key=lambda n: (n.start, n.midi))
    pc_tp = _match(melody, ref, lambda p: p % 12)
    ex_tp = _match(melody, ref, lambda p: p)
    pc_p = pc_tp / len(melody) if melody else 0.0
    pc_r = pc_tp / len(ref) if ref else 0.0
    pc_f1 = (2 * pc_p * pc_r / (pc_p + pc_r)) if (pc_p + pc_r) else 0.0
    ex_p = ex_tp / len(melody) if melody else 0.0
    ex_r = ex_tp / len(ref) if ref else 0.0
    ex_f1 = (2 * ex_p * ex_r / (ex_p + ex_r)) if (ex_p + ex_r) else 0.0
    ref_onsets = {round(n.start, 4) for n in ref}
    out_onsets = {round(n.start, 4) for n in melody}
    covered = sum(1 for s in ref_onsets if any(abs(s - o) <= TOL for o in out_onsets))
    novel = sum(1 for s in out_onsets if any(abs(s - r) <= TOL for r in ref_onsets))
    return {
        "n_ref": len(ref), "n_out": len(melody),
        "pc_f1": round(pc_f1, 4), "exact_f1": round(ex_f1, 4),
        "octave_error_rate": round((pc_tp - ex_tp) / pc_tp, 4) if pc_tp else 0.0,
        "onset_recall": round(covered / len(ref_onsets), 4) if ref_onsets else 0.0,
        "onset_precision": round(novel / len(out_onsets), 4) if out_onsets else 0.0,
        "mean_pitch": round(sum(n.midi for n in melody) / len(melody), 2) if melody else 0.0,
    }


def tune_block(melody) -> int:
    ps = [n.midi for n in sorted(melody, key=lambda n: n.start)]
    iv = [b - a for a, b in zip(ps, ps[1:])]
    if not iv:
        return 0
    return max(b.size for b in SequenceMatcher(None, CANON_IV, iv,
                                               autojunk=False).get_matching_blocks())


# --------------------------------------------------------------------------
# timing helpers (M7)
# --------------------------------------------------------------------------
def time_pick(score: Score, runs: int = 5) -> float:
    pick_melody_voice(score)
    timings = []
    for _ in range(runs):
        t = time.perf_counter()
        pick_melody_voice(score)
        timings.append((time.perf_counter() - t) * 1000)
    return round(statistics.median(timings), 2)


def synthetic_score(n_voices: int, n_notes: int = 60) -> Score:
    voices = []
    for i in range(n_voices):
        base = 40 + (i % 30)
        notes = [Note(base + ((j * 3) % 5) - 2, round(j * 1.2, 6), 0.9,
                      voice_index=i, velocity=80) for j in range(n_notes)]
        voices.append(Voice(f"V{i}", notes, program=73, channel=i % 16))
    return Score(voices=voices)


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------
def run(midi_dir: pathlib.Path | None, json_path: str | None) -> int:
    rows = []
    missing = []
    for case in CASES:
        data = load_case_bytes(case, midi_dir)
        if data is None:
            missing.append(case["key"])
            continue
        score = parse_input(data, "midi")
        gt_idx, ref = reference_line(case, score)
        if ref is None:
            missing.append(f"{case['key']} (GT voice not found)")
            continue
        picked = pick_melody_voice(score)
        pick_ms = time_pick(score)
        melody, _ = extract_melody(score)
        metrics = evaluate(melody, ref)
        name = score.voices[picked].name
        correct = name in case["accepted"]
        passed = bool(correct and metrics["pc_f1"] >= 0.85)
        delta = metrics["pc_f1"] - case["baseline_pc_f1"]
        rows.append({
            "key": case["key"], "title": case["title"], "voices": len(score.voices),
            "gt": case["gt_track"], "gt_index": gt_idx,
            "picked": name, "picked_index": picked,
            "voice_correct": correct, "pass": passed,
            "pc_f1": metrics["pc_f1"], "exact_f1": metrics["exact_f1"],
            "baseline_pc_f1": case["baseline_pc_f1"], "delta_pc_f1": round(delta, 4),
            "onset_recall": metrics["onset_recall"],
            "onset_precision": metrics["onset_precision"],
            "mean_pitch": metrics["mean_pitch"],
            "tune_block": tune_block(melody) if case["tune"] else None,
            "pick_ms": round(pick_ms, 2),
            "diagnostic": bool(case.get("diagnostic")),
        })

    scored = [r for r in rows if not r["diagnostic"]]
    # ----- acceptance checks (M1-M4, M7) -----
    m1 = sum(1 for r in scored if r["pass"]) == 8 and len(scored) == 8
    m2_rows = [r for r in scored if r["key"] == "concert_band"]
    m2 = bool(m2_rows and m2_rows[0]["voice_correct"]
              and 65 <= m2_rows[0]["mean_pitch"] <= 77)
    m3_rows = [r for r in scored if r["key"] == "local_ng4yu"]
    m3 = bool(m3_rows and m3_rows[0]["voice_correct"]
              and (m3_rows[0]["tune_block"] or 0) >= 15)
    good = [r for r in scored if r["key"] not in ("concert_band", "local_ng4yu")]
    m4 = all(r["delta_pc_f1"] >= -0.02 for r in good)
    timing_20 = next((r["pick_ms"] for r in scored if r["key"] == "concert_band"), None)
    timing_60 = time_pick(synthetic_score(60))
    m7 = (timing_20 is not None and timing_20 < 50) and timing_60 < 150

    report = {
        "tool": "bench_midi_voice",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "data_sources": {"library_db": str(LIBRARY_DB), "fallback_midi_dir": str(TMP_MIDI)},
        "missing": missing,
        "cases": rows,
        "summary": {
            "scored": len(scored), "passed": sum(1 for r in scored if r["pass"]),
            "avg_pc_f1": round(sum(r["pc_f1"] for r in scored) / len(scored), 4) if scored else 0.0,
            "avg_exact_f1": round(sum(r["exact_f1"] for r in scored) / len(scored), 4) if scored else 0.0,
            "m1_all_pass": m1, "m2_concert_band": m2, "m3_local_ng4yu": m3,
            "m4_no_regression": m4, "m7_timing": m7,
            "timing_20_voices_ms": timing_20, "timing_60_voices_ms": timing_60,
        },
    }

    # ----- table -----
    print(f"{'case':16s} {'voices':>6s} {'GT':<22s} {'picked':<24s} {'pcF1':>6s} "
          f"{'base':>6s} {'Δ':>7s} {'pass':>5s} {'tune':>4s} {'ms':>6s}")
    for r in rows:
        print(f"{r['key']:16s} {r['voices']:6d} {r['gt'][:22]:22s} {r['picked'][:24]:24s} "
              f"{r['pc_f1']:6.3f} {r['baseline_pc_f1']:6.3f} {r['delta_pc_f1']:+7.3f} "
              f"{('OK' if r['pass'] else 'FAIL'):>5s} "
              f"{(r['tune_block'] if r['tune_block'] is not None else '-'):>4} {r['pick_ms']:6.2f}")
    print()
    s = report["summary"]
    print(f"M1 8/8 pass: {'PASS' if m1 else 'FAIL'} ({s['passed']}/{s['scored']})   "
          f"M2 concert band: {'PASS' if m2 else 'FAIL'}   "
          f"M3 local NG4YU: {'PASS' if m3 else 'FAIL'}   "
          f"M4 no regression: {'PASS' if m4 else 'FAIL'}")
    print(f"M7 timing: 20 voices {timing_20} ms (<50), 60 voices {timing_60} ms (<150): "
          f"{'PASS' if m7 else 'FAIL'}")
    if missing:
        print(f"missing/skipped: {missing}")

    if json_path == "-":
        print(json.dumps(report, ensure_ascii=False, indent=1))
    else:
        target = pathlib.Path(json_path) if json_path else (
            DEFAULT_JSON if pathlib.Path("/home/luo/dsh").exists() else FALLBACK_JSON)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(report, ensure_ascii=False, indent=1))
        print(f"wrote {target}")
    return 0 if (m1 and m2 and m3 and m4 and m7) else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--midi-dir", help="directory with <case>.mid files")
    ap.add_argument("--json", help="JSON output path, '-' for stdout")
    args = ap.parse_args()
    middle = pathlib.Path(args.midi_dir) if args.midi_dir else None
    return run(middle, args.json)


if __name__ == "__main__":
    raise SystemExit(main())
