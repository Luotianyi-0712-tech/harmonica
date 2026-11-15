#!/usr/bin/env python
"""16-page jianpu OCR benchmark: baseline / compare for the v3 P0 work.

Runs ``tools.jianpu_omr_rapid.recognize_image`` on the 简谱之家 corpus (8
queries × first 2 pages, saved under ``/home/luo/dsh/tmp/jianpu-bench/src``) and
records the metrics from docs/v3/p0-plan.md §2.3:

* ``parse_ok``       ``parse_number_text`` returns at least one note (J1)
* ``notes``          parsed note count
* ``measures_ok``    measures whose note durations add up to the meter (J2)
* ``measures_checked``
* ``err``            ``ERR_FORMAT`` message when the text does not parse (J3)
* ``low_conf``       runner low-confidence entries (J7)
* ``text_chars``     editable text retained (J7)
* ``elapsed``        seconds per page, preprocessing included (J6)

Usage::

    python tools/bench_jianpu_ocr.py --baseline
    python tools/bench_jianpu_ocr.py --compare tmp/jianpu-ocr/baseline.json
    python tools/bench_jianpu_ocr.py --src DIR --out result.json

``--baseline`` writes ``tmp/jianpu-ocr/baseline.json`` (a pre-change snapshot).
``--compare OLD.json`` re-runs the corpus with the *current* code and prints a
before/after table plus the J1/J2/J4/J6 checks against the P0 thresholds.

The benchmark itself is offline: images are read from disk, no network. Tests
never call this script; they import the small pure helpers (``parse_quality``,
``summarise``) so CI does not need the RapidOCR runtime.
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

DEFAULT_SRC = Path("/home/luo/dsh/tmp/jianpu-bench/src")
DEFAULT_BASELINE = ROOT / "tmp" / "jianpu-ocr" / "baseline.json"
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}

# docs/v3/p0-plan.md §2.3 (Lead revised 2026-11-15: J1 ≥14/16, J2 ≥0.65,
# J6 median ≤30 s / slowest ≤45 s).
TARGET_PARSE = 14
MIN_PARSE = 12
MUST_PARSE = "童话_445698"
TARGET_MEDIAN_RATIO = 0.65
TARGET_MEDIAN_SECONDS = 30.0
TARGET_MAX_SECONDS = 45.0
MIN_TONGHUA_MEASURES = 8
MIN_TONGHUA_NOTES = 60


# ---------------------------------------------------------------------------
# pure helpers (unit-testable without RapidOCR)
# ---------------------------------------------------------------------------


_NOTE_TOKEN_RE = re.compile(
    r"\A[\uFF08\(\u3010]*[0-7][\uFF09\)\u3011]*[\uFF5E\u301C_\u00B7]*\Z")


def _token_beats(tok: str) -> float | None:
    """Beats for one note/rest token (``None`` for header/bar tokens)."""
    if tok in ("|", "-", "—"):
        return None
    if not _NOTE_TOKEN_RE.match(tok):
        return None
    marks = tok.rstrip()
    ties = marks.count("～") + marks.count("〜")
    underlines = marks.count("_")
    dots = marks.count("·")
    base = (1.0 / (2 ** underlines)) *         ((2 - 0.5 ** dots) if dots else 1.0)
    return base + ties


def measure_quality(text: str) -> tuple[int, int]:
    """(measures_ok, measures_checked) measured over the **text tokens**.

    Rests count towards a bar, exactly like the app's
    ``backend.omr_service._measure_report`` (which folds rests back in). This
    matters for the P0 work: padding a short measure with a rest must improve
    the score, not be invisible. A bar is OK when its token durations add up to
    the meter within a 0.25-beat tolerance.
    """
    from engine.score import beats_per_measure

    tokens = (text or "").split()
    meter = "4/4"
    for tok in tokens[:3]:
        if "/" in tok and re.match(r"^\d{1,2}/\d{1,2}$", tok):
            meter = tok
            break
    try:
        bar = beats_per_measure(meter)
    except Exception:
        bar = 4.0

    totals: dict[int, float] = {}
    measure = 1
    previous: float | None = None
    for tok in tokens:
        if tok == "|":
            measure += 1
            previous = None
            continue
        if tok in ("-", "—"):
            if previous is not None:
                totals[measure] = totals.get(measure, 0.0) + 1.0
            continue
        beats = _token_beats(tok)
        if beats is None:
            continue
        totals[measure] = totals.get(measure, 0.0) + beats
        previous = beats
    checked = max(totals) if totals else 0
    ok = sum(1 for total in totals.values() if abs(total - bar) <= 0.25)
    return ok, checked


def parse_quality(text: str) -> dict:
    """Parse a runner text and derive the benchmark fields.

    ``err`` is a **parser** failure (J3 ``ERR_FORMAT``); a page with no OCR
    notes at all is reported as ``empty=True`` and is a J1 miss, not a token
    failure. Keeping the two separate stops an empty page from masquerading as
    an ``ERR_FORMAT`` regression.
    """
    from engine.jianputext import parse_number_text

    payload = {
        "parse_ok": False, "notes": 0, "measures_ok": 0,
        "measures_checked": 0, "err": "", "empty": False,
    }
    if not (text or "").strip():
        payload["empty"] = True
        return payload
    try:
        score = parse_number_text(text)
    except Exception as exc:  # noqa: BLE001 - this *is* the J3 metric
        payload["err"] = str(exc)
        return payload
    notes = len(score.voices[0].notes) if score.voices else 0
    ok, checked = measure_quality(text)
    payload.update({
        "parse_ok": notes > 0,
        "notes": notes,
        "measures_ok": ok,
        "measures_checked": checked,
    })
    return payload


def _is_jianpu_row(row: dict) -> bool:
    """J1/J2/J3/J6 count jianpu or unknown; staff pages are a separate bucket.

    The search corpus also contains 五线谱 pages (the 简谱之家 result list mixes
    both): running numbered-notation OCR on them says nothing about this task,
    and an empty text there is not an ``ERR_FORMAT``. ``unknown`` is kept
    because a dense jianpu page (e.g. 童话_445698) may not be confident enough
    for the classifier but still belongs to the numbered-notation benchmark.
    """
    return (str(row.get("notation") or "unknown").lower()
            in ("jianpu", "unknown"))


def summarise(rows: list[dict]) -> dict:
    """Aggregate rows into the J1/J2/J4/J6 numbers used by the report."""
    scored = [r for r in rows if _is_jianpu_row(r)]
    staff = [r for r in rows if not _is_jianpu_row(r)]
    scored_total = len(scored)
    parsed = [r for r in scored if r.get("parse_ok")]
    ratios = [r["measures_ok"] / r["measures_checked"]
              for r in scored if r.get("measures_checked")]
    elapsed = [float(r.get("elapsed") or 0.0) for r in scored]
    tonghua = next((r for r in scored
                    if MUST_PARSE in str(r.get("file", ""))), None)
    parse_errors = [r for r in scored if r.get("err")
                    and str(r.get("err")) != "empty text"]
    # When the classifier removes staff pages the denominator shrinks (13 in
    # this corpus); require every remaining page to parse rather than the
    # absolute 14/16 from the plan's original 16-page assumption.
    target = min(TARGET_PARSE, scored_total)
    floor = min(MIN_PARSE, scored_total)
    return {
        "pages": len(rows),
        "scored_pages": scored_total,
        "staff_pages": [r.get("file") for r in staff],
        "parse_ok": len(parsed),
        "parse_rate": (len(parsed) / scored_total) if scored_total else 0.0,
        "err_format": len(parse_errors),
        "errors": [r.get("file") for r in parse_errors],
        "empty_pages": [r.get("file") for r in scored
                        if r.get("empty") or str(r.get("err")) == "empty text"],
        "median_measures_ratio": statistics.median(ratios) if ratios else 0.0,
        "median_seconds": statistics.median(elapsed) if elapsed else 0.0,
        "max_seconds": max(elapsed) if elapsed else 0.0,
        "tonghua": tonghua,
        "j1": len(parsed) >= target,
        "j1_floor": len(parsed) >= floor and bool(
            tonghua and tonghua.get("parse_ok")),
        "j2": bool(ratios and statistics.median(ratios) >= TARGET_MEDIAN_RATIO),
        "j3": all(not r.get("err") for r in scored),
        "j4": bool(tonghua and tonghua.get("parse_ok")
                   and tonghua.get("measures_checked", 0) >= MIN_TONGHUA_MEASURES
                   and tonghua.get("notes", 0) >= MIN_TONGHUA_NOTES),
        "j6": bool(elapsed and statistics.median(elapsed) <= TARGET_MEDIAN_SECONDS
                   and max(elapsed) <= TARGET_MAX_SECONDS),
    }


# ---------------------------------------------------------------------------
# runner side
# ---------------------------------------------------------------------------


def _files(src: Path, limit: int | None = None) -> list[Path]:
    files = sorted(p for p in src.iterdir()
                   if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES)
    return files[:limit] if limit else files


def classify_image(path: Path) -> dict:
    """Classify the notation family on the general (staff-path) preprocessing.

    ``classify`` relies on long horizontal runs / glyph statistics and is more
    reliable at the staff path's 2000 px minimum side: the 1600 px jianpu prep
    turned e.g. 后来_442643_2 from ``jianpu`` into ``unknown``. Classification
    and OCR are separate concerns, so we classify on ``prepare`` and run the
    numbered-notation OCR on ``prepare_jianpu``.
    """
    from engine.omr import preprocess
    from engine.omr.classify import classify

    data = path.read_bytes()
    prepared = preprocess.prepare_jianpu(data, path.name)
    class_input = preprocess.prepare(data, path.name)
    info = classify(class_input.to_array())
    return {
        "notation": info.notation,
        "notation_confidence": round(float(info.confidence), 3),
        "notation_reason": info.reason,
        "prepared": prepared,
    }


def run_page(path: Path) -> dict:
    from tools.jianpu_omr_rapid import recognize_gray

    started = time.perf_counter()
    row = {"file": path.name, "image": str(path),
           "query": path.name.split("_", 1)[0]}
    try:
        classified = classify_image(path)
    except Exception as exc:  # noqa: BLE001 - record, never abort the corpus
        classified = {"notation": "unknown", "notation_confidence": 0.0,
                      "notation_reason": f"classify failed: {exc}",
                      "prepared": None}
    row.update({k: classified[k] for k in
                ("notation", "notation_confidence", "notation_reason")})
    prepared = classified.get("prepared")
    if prepared is None:
        row.update({"elapsed": round(time.perf_counter() - started, 2),
                    "err": "", "empty": True, "parse_ok": False,
                    "notes": 0, "measures_ok": 0, "measures_checked": 0,
                    "low_conf": 0, "text_chars": 0, "warnings": []})
        return row
    try:
        result = recognize_gray(prepared.to_array())
    except Exception as exc:  # noqa: BLE001 - record, never abort the corpus
        row.update({"elapsed": round(time.perf_counter() - started, 2),
                    "err": f"{type(exc).__name__}: {exc}", "parse_ok": False,
                    "notes": 0, "measures_ok": 0, "measures_checked": 0,
                    "low_conf": 0, "text_chars": 0, "warnings": []})
        return row

    elapsed = time.perf_counter() - started
    text = result.get("text") or ""
    quality = parse_quality(text)
    row.update(quality)
    row.update({
        "elapsed": round(elapsed, 2),
        "rows": result.get("rows", 0),
        "low_conf": len(result.get("low_confidence") or []),
        "filtered_words": result.get("filtered_words", 0),
        "filtered_lines": result.get("filtered_lines", 0),
        "text_chars": len(text),
        "warnings": (result.get("warnings") or [])[:8],
        "text_head": text[:160],
        "version": result.get("version", ""),
    })
    return row


def run_corpus(src: Path, limit: int | None = None,
               progress: bool = True) -> dict:
    files = _files(src, limit)
    rows: list[dict] = []
    for index, path in enumerate(files, 1):
        row = run_page(path)
        rows.append(row)
        if progress:
            status = "OK" if row.get("parse_ok") else "FAIL"
            print(f"[{index:02d}/{len(files)}] {path.name:34s} "
                  f"{row.get('notation', '?'):7s} {status:4s} "
                  f"notes={row.get('notes', 0):4d} "
                  f"meas={row.get('measures_ok', 0)}/"
                  f"{row.get('measures_checked', 0)} "
                  f"{row.get('elapsed', 0):5.1f}s", flush=True)
    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "src": str(src),
        "code_version": _runner_version(),
        "rows": rows,
        "summary": summarise(rows),
    }


def _runner_version() -> str:
    try:
        from tools import jianpu_omr_rapid

        return str(getattr(jianpu_omr_rapid, "VERSION", ""))
    except Exception:  # pragma: no cover - diagnostics only
        return ""


# ---------------------------------------------------------------------------
# report
# ---------------------------------------------------------------------------


def _ratio(row: dict) -> float:
    checked = row.get("measures_checked") or 0
    return (row.get("measures_ok") or 0) / checked if checked else 0.0


def print_table(rows: list[dict]) -> None:
    print(f"{'file':34s} {'OK':>4s} {'notes':>6s} {'measures':>12s} "
          f"{'ratio':>6s} {'low':>4s} {'time':>7s}")
    for row in rows:
        print(f"{row['file']:34s} "
              f"{'yes' if row.get('parse_ok') else 'NO':>4s} "
              f"{row.get('notes', 0):6d} "
              f"{row.get('measures_ok', 0):5d}/{row.get('measures_checked', 0):<6d} "
              f"{_ratio(row):6.2f} "
              f"{row.get('low_conf', 0):4d} "
              f"{row.get('elapsed', 0):6.1f}s")


def print_summary(summary: dict) -> None:
    print("\nsummary:")
    print(f"  scored pages      {summary['scored_pages']}/{summary['pages']} "
          f"(staff excluded: {len(summary.get('staff_pages') or [])})")
    print(f"  parse_ok          {summary['parse_ok']}/{summary['scored_pages']} "
          f"({summary['parse_rate']:.1%})")
    print(f"  median meas ratio {summary['median_measures_ratio']:.3f}")
    print(f"  ERR_FORMAT        {summary['err_format']}")
    if summary.get("empty_pages"):
        print(f"  empty pages       {len(summary['empty_pages'])} "
              f"({', '.join(summary['empty_pages'])})")
    print(f"  elapsed median    {summary['median_seconds']:.1f}s  "
          f"max {summary['max_seconds']:.1f}s")
    tonghua = summary.get("tonghua") or {}
    print(f"  童话_445698        parse={bool(tonghua.get('parse_ok'))} "
          f"notes={tonghua.get('notes', 0)} "
          f"measures={tonghua.get('measures_checked', 0)}")
    if summary.get("staff_pages"):
        print("  staff (separate): " + ", ".join(summary["staff_pages"]))
    checks = [("J1", summary["j1"]), ("J1-floor", summary["j1_floor"]),
              ("J2", summary["j2"]), ("J3", summary["j3"]),
              ("J4", summary["j4"]), ("J6", summary["j6"])]
    print("  checks: " + "  ".join(
        f"{name}={'PASS' if ok else 'FAIL'}" for name, ok in checks))


def compare(old, new: dict) -> bool:
    old_list = old.get("rows", []) if isinstance(old, dict) else list(old)
    new_list = new.get("rows", []) if isinstance(new, dict) else list(new)
    old_rows = {r["file"]: r for r in old_list}
    new_rows = {r["file"]: r for r in new_list}
    names = [r["file"] for r in new_list]
    print(f"{'file':34s} {'before':^28s} {'after':^34s}")
    print(f"{'':34s} {'parse notes meas':^28s} {'kind parse notes meas':^34s}")
    for name in names:
        b = old_rows.get(name, {})
        a = new_rows.get(name, {})
        bm = f"{b.get('measures_ok', 0)}/{b.get('measures_checked', 0)}"
        am = f"{a.get('measures_ok', 0)}/{a.get('measures_checked', 0)}"
        print(f"{name:34s} "
              f"{('Y' if b.get('parse_ok') else 'N'):>5s} "
              f"{b.get('notes', 0):5d} {bm:>8s}   "
              f"{str(a.get('notation', '?')):7s} "
              f"{('Y' if a.get('parse_ok') else 'N'):>5s} "
              f"{a.get('notes', 0):5d} {am:>8s}   "
              f"{a.get('elapsed', 0):5.1f}s")
    old_summary = (old.get("summary") if isinstance(old, dict) else None) \
        or summarise(old_list)
    print("\nbefore:", json.dumps(old_summary, ensure_ascii=False))
    print("after: ", json.dumps(new["summary"], ensure_ascii=False))
    return all(new["summary"][key] for key in
               ("j1_floor", "j2", "j3", "j4", "j6"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--src", default=str(DEFAULT_SRC),
                        help=f"image corpus directory (default {DEFAULT_SRC})")
    parser.add_argument("--out", default="", help="write the current run here")
    parser.add_argument("--baseline", action="store_true",
                        help=f"write {DEFAULT_BASELINE} (pre-change snapshot)")
    parser.add_argument("--compare", default="",
                        help="compare current run against this baseline JSON")
    parser.add_argument("--limit", type=int, default=0,
                        help="only the first N images (debugging)")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    src = Path(args.src)
    if not src.is_dir():
        print(f"corpus directory not found: {src}", file=sys.stderr)
        return 2
    if not _files(src, args.limit or None):
        print(f"no images in {src}", file=sys.stderr)
        return 2

    data = run_corpus(src, args.limit or None, progress=not args.quiet)
    if not args.quiet:
        print()
        print_table(data["rows"])
        print_summary(data["summary"])

    if args.baseline:
        DEFAULT_BASELINE.parent.mkdir(parents=True, exist_ok=True)
        DEFAULT_BASELINE.write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\nwrote baseline: {DEFAULT_BASELINE}")
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                       encoding="utf-8")
        print(f"wrote: {out}")
    if args.compare:
        old = json.loads(Path(args.compare).read_text(encoding="utf-8"))
        ok = compare(old, data)
        if args.out:
            print(f"\ncomparison written alongside {args.out}")
        return 0 if ok else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
