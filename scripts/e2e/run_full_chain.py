#!/usr/bin/env python
"""End-to-end chain harness for the v2 web app.

Runs fast cases by default (MIDI/MusicXML import, target switch, export,
interchange, library search/convert). ``--slow`` adds one jianpu OMR and one
synthetic audio job (basic-pitch), which take ~10s/~20s.

Usage:
    python scripts/e2e/run_full_chain.py --all --report artifacts/e2e/report.md
"""
from __future__ import annotations

import argparse
import io
import json
import os
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
import sys  # noqa: E402
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
os.environ.setdefault("LIBRARY_DB", str(ROOT.parents[1] / "harp-tab-data" / "library.db"))

from fastapi.testclient import TestClient  # noqa: E402
from backend.main import app  # noqa: E402
from engine.parsing import parse_input  # noqa: E402

client = TestClient(app)
ART = ROOT / "artifacts" / "e2e"


def _import_file(path: Path, fmt: str = "auto") -> dict:
    data = path.read_bytes()
    r = client.post("/api/import",
                    files={"file": (path.name, data, "application/octet-stream")},
                    data={"fmt": fmt})
    if r.status_code != 200:
        raise AssertionError(f"import {path.name}: {r.status_code} {r.text[:300]}")
    return r.json()


def _render(score: dict, backend: str) -> dict:
    r = client.post("/api/render", json={"score": score,
                                         "options": {"backend": backend,
                                                     "bend_level": "L2"}})
    if r.status_code != 200:
        raise AssertionError(f"render {backend}: {r.status_code} {r.text[:300]}")
    return r.json()


def _export(score: dict, fmt: str) -> bytes:
    r = client.post("/api/export", json={"score": score, "format": fmt,
                                          "options": {"backend": "chromatic"}})
    if r.status_code != 200:
        raise AssertionError(f"export {fmt}: {r.status_code} {r.text[:300]}")
    return r.content


def case_import_export(path: Path) -> dict:
    t0 = time.time()
    first = _import_file(path, "auto")
    assert first["schema"] == "harp-tab/v2"
    assert first["events"], "no events"
    assert first["layers"]["jianpu"]["layout"]["items"]
    assert first["layers"]["text_v2"]
    results = {"import_ms": int((time.time() - t0) * 1000),
               "events": len(first["events"]),
               "measures": len(first["score"]["measures"]),
               "key": first["key_label"]}
    for backend in ("chromatic", "diatonic", "tremolo"):
        r = _render(first["score"], backend)
        assert r["events"], backend
        assert r["target"]["backend"] == backend
        results[f"{backend}_events"] = len(r["events"])
        if backend == "chromatic":
            png = _export(first["score"], "png")
            pdf = _export(first["score"], "pdf")
            svg = _export(first["score"], "svg")
            mid = _export(first["score"], "midi")
            txt = _export(first["score"], "text")
            assert png[:8] == b"\x89PNG\r\n\x1a\n"
            assert png[12:16] == b"IHDR"
            assert pdf[:4] == b"%PDF"
            assert svg.startswith(b"<svg")
            assert mid[:4] == b"MThd"
            assert txt.strip()
            # exported MIDI must parse back with the same pitch sequence
            back = parse_input(mid, "midi")
            from engine.score import normalize
            normalize(back)
            from engine.melody import extract_melody
            melody, _ = extract_melody(back)
            assert [n.midi for n in melody] == [n["midi"] for n in first["melody"]], \
                "exported MIDI doesn't round-trip"
            results["export_png_bytes"] = len(png)
            results["export_pdf_bytes"] = len(pdf)
    return results


def case_interchange() -> dict:
    legacy = client.post("/api/interchange", json={
        "text": "1b 2d 3d-2 4b | 5d 6b 7d 8b", "fmt": "auto",
        "options": {"backend": "chromatic"}})
    assert legacy.status_code == 200, legacy.text
    lj = legacy.json()
    assert len(lj["events"]) == 8
    assert lj["fidelity"]["rhythm_exact"] is False
    block = client.post("/api/interchange", json={
        "text": lj["layers"]["text_v2"], "fmt": "auto",
        "options": {"backend": "chromatic"}})
    assert block.status_code == 200, block.text
    bj = block.json()
    assert len(bj["events"]) == 8
    assert bj["fidelity"]["rhythm_exact"] is True
    return {"legacy_events": 8, "roundtrip_events": 8,
            "roundtrip_fidelity": bj["fidelity"]}


def case_library() -> dict:
    r = client.get("/api/library/search", params={"q": "minuet", "page_size": 3})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["total"] > 0
    first = next((x for x in body["results"] if x["tier"] == "A"), None)
    assert first, "no A result"
    rr = client.post(f"/api/library/pieces/{first['id']}/convert",
                     json={"options": {"backend": "chromatic",
                                       "harp_key": "C", "position": 1}})
    assert rr.status_code == 200, rr.text
    out = rr.json()
    assert out["schema"] == "harp-tab/v2" and out["events"]
    return {"total": body["total"], "piece": first["title"],
            "events": len(out["events"]), "license": first["license"]}



def case_chinese_search() -> dict:
    """Chinese/pinyin search must reach A aliases or actionable B rows."""
    checks = {}
    for q, expect_a in [("小星星", True), ("致爱丽丝", True),
                        ("贝多芬", True), ("周杰伦", True)]:
        body = client.get("/api/library/search", params={"q": q, "page_size": 2}).json()
        assert body["total"] > 0, f"{q}: no A result"
        assert body.get("matched_query"), f"{q}: no alias match"
        checks[q] = {"A": body["total"], "matched": body["matched_query"]}
    for q in ("伍佰", "伍佰的歌", "洛天依", "洛天依的歌",
              "突然的自我", "挪威的森林", "权御天下", "达拉崩吧",
              "普通disco", "九九八十一"):
        body = client.get("/api/library/search", params={"q": q, "page_size": 2}).json()
        assert body.get("external_results"), f"{q}: no B row"
        assert body.get("search_cards"), f"{q}: no origin-site cards"
        checks[q] = {"B": len(body["external_results"]),
                     "first": [x["title"] for x in body["external_results"][:2]]}
    return checks


def case_omr() -> dict:
    img = ROOT / "tests" / "fixtures" / "repo-samples" / "twinkle.jianpu.png"
    if not img.exists():
        return {"skipped": "no jianpu fixture"}
    r = client.post("/api/jobs/omr",
                    files={"file": (img.name, img.read_bytes(), "image/png")},
                    data={"notation": "jianpu"})
    assert r.status_code == 202, r.text
    jid = r.json()["job_id"]
    for _ in range(120):
        j = client.get(f"/api/jobs/{jid}").json()
        if j["status"] in ("succeeded", "failed", "cancelled"):
            assert j["status"] == "succeeded", j.get("error")
            return {"engine": j["result"].get("omr", {}).get("engine"),
                    "events": len(j["result"].get("events", []))}
        time.sleep(0.5)
    raise AssertionError("omr timeout")


def case_audio() -> dict:
    wav = Path("/tmp/test_audio.wav")
    if not wav.exists():
        return {"skipped": "no wav fixture"}
    r = client.post("/api/jobs/audio",
                    files={"file": (wav.name, wav.read_bytes(), "audio/wav")},
                    data={"mode": "mono", "grid": "1/16"})
    assert r.status_code == 202, r.text
    jid = r.json()["job_id"]
    for _ in range(120):
        j = client.get(f"/api/jobs/{jid}").json()
        if j["status"] in ("succeeded", "failed", "cancelled"):
            assert j["status"] == "succeeded", j.get("error")
            return {"events": len(j["result"].get("events", []))}
        time.sleep(0.5)
    raise AssertionError("audio timeout")


CASES = {
    "twinkle": lambda: case_import_export(ROOT / "examples" / "twinkle.musicxml"),
    "ode": lambda: case_import_export(ROOT / "examples" / "ode_to_joy.musicxml"),
    "birthday": lambda: case_import_export(ROOT / "examples" / "happy_birthday.musicxml"),
    "interchange": case_interchange,
    "library": case_library,
    "chinese_search": case_chinese_search,
    "omr_jianpu": case_omr,
    "audio": case_audio,
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", action="append", default=[])
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--slow", action="store_true")
    ap.add_argument("--report", default="")
    args = ap.parse_args()
    names = args.case or (["twinkle", "ode", "birthday", "interchange", "library"]
                          + (["omr_jianpu", "audio"] if args.slow else []))
    if args.all:
        names = list(CASES)
    report = {"run_id": time.strftime("%Y-%m-%dT%H:%M:%S"), "cases": []}
    failed = 0
    for name in names:
        t = time.time()
        try:
            data = CASES[name]()
            report["cases"].append({"case": name, "status": "passed",
                                    "ms": int((time.time() - t) * 1000),
                                    "data": data})
            print(f"PASS {name}: {data}")
        except Exception as exc:  # noqa: BLE001
            failed += 1
            report["cases"].append({"case": name, "status": "failed",
                                    "ms": int((time.time() - t) * 1000),
                                    "error": str(exc),
                                    "trace": traceback.format_exc()[-2000:]})
            print(f"FAIL {name}: {exc}")
    report["summary"] = {"total": len(names), "passed": len(names) - failed,
                         "failed": failed}
    if args.report:
        p = Path(args.report)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(report, ensure_ascii=False, indent=2))
        md = [f"# E2E report {report['run_id']}", "",
              f"- total: {len(names)}; passed: {len(names)-failed}; failed: {failed}", ""]
        for c in report["cases"]:
            md.append(f"- **{c['case']}**: {c['status']} ({c['ms']}ms)")
            if c.get("error"):
                md.append(f"  - `{c['error']}`")
        p.with_suffix(".md").write_text("\n".join(md))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
