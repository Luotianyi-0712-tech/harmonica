"""Fixture-corpus tests for M3: f01-f12, golden SVGs, independent references."""
from __future__ import annotations

import hashlib
import json
import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "fixtures" / "jianpu"))

from engine.durations import value_of            # noqa: E402
from engine.jianpu import layout_all, to_svg     # noqa: E402
from loader import (FIXTURE_DIR, FIXTURE_NAMES, build_jianpu,  # noqa: E402
                    cases, load)

GOLDEN = ROOT / "tests" / "golden" / "jianpu"
SINGLE_CASE_GOLDEN = [f"f{i:02d}" for i in range(1, 12)]


def test_fixture_corpus_is_complete():
    files = sorted(p.name for p in FIXTURE_DIR.glob("f*.json"))
    assert files == [f"{name}.json" for name in FIXTURE_NAMES]
    for name in FIXTURE_NAMES:
        fixture = load(name)
        assert fixture["id"] == name
        assert cases(fixture), f"{name} has no cases"


@pytest.mark.parametrize("name", FIXTURE_NAMES)
def test_fixture_ir_layout_invariants(name):
    fixture = load(name)
    for case in cases(fixture):
        js = build_jianpu(case)
        label = f"{name} {case.get('title', '')}"
        assert js.events, f"{label}: no events"
        assert not js.warnings, f"{label}: warnings {js.warnings}"

        # I1: every measure sums to its declared beat count.
        for measure in js.measure_list:
            total = sum(e.beats for e in js.events
                        if e.measure == measure.number)
            assert abs(total - measure.beats) < 1e-6, (
                f"{label}: m{measure.number} {total} != {measure.beats}")

        # Duration reverse must be exact for every single-symbol event.
        for event in js.events:
            if event.tuplet:
                continue
            expected = value_of(event.underlines, event.dashes, event.dots)
            assert abs(expected - event.beats) < 1e-6, (
                f"{label}: duration {event.beats} spelled as {event.marks}")

        pages = layout_all(js)
        assert pages, f"{label}: no pages"
        assert sum(len(page["hitboxes"]) for page in pages) == len(js.events)
        for page in pages:
            assert page["schema"] == "harp-jianpu-layout/v1"
            assert page["page"] == {"width": 2480, "height": 3508,
                                    "dpi": 300,
                                    "margin": [236, 212, 236, 212]}
            assert page["meta"]["pages"] == len(pages)
            for item in page["items"]:
                for key in ("x", "y", "cx", "cy", "x1", "y1", "x2", "y2", "r"):
                    if key in item:
                        assert math.isfinite(item[key]), (label, key, item)
                assert item.get("width", 0) >= 0
                assert item.get("size", 0) >= 0
            for hit in page["hitboxes"]:
                assert hit["w"] > 0 and hit["h"] > 0


def test_f08_barlines_and_endings_reach_layout():
    js = build_jianpu(cases(load("f08"))[0])
    styles = [i["style"] for i in layout_all(js)[0]["items"]
              if i["type"] == "barline"]
    assert "double" in styles
    assert "repeat_start" in styles
    assert "repeat_end" in styles
    endings = {e.ending for e in js.events if e.ending}
    assert endings == {1, 2}
    by_measure = {}
    for event in js.events:
        by_measure.setdefault(event.measure, set()).add(event.barline)
    assert by_measure[2] == {"double"}
    assert by_measure[3] == {"repeat_start"}
    assert by_measure[4] == {"repeat_end"}


def test_f04_cross_measure_and_cross_line_ties():
    js = build_jianpu(cases(load("f04"))[0])
    ties = [e for e in js.events if e.tie_to_next]
    assert ties, "f04 should carry ties"
    pages = layout_all(js)
    tie_items = [i for page in pages for i in page["items"]
                 if i.get("class") == "tie"]
    assert tie_items, "ties must be drawn"


def test_f03_triplets_grouped_in_layout():
    js = build_jianpu(cases(load("f03"))[0])
    triplet_events = [e for e in js.events if e.tuplet]
    assert len(triplet_events) == 12        # 4 groups of 3
    assert all(e.tuplet == (3, 2) for e in triplet_events)
    brackets = [i for i in layout_all(js)[0]["items"]
                if i["type"] == "tuplet"]
    assert len(brackets) == 4               # one bracket per group
    assert all(b["text"] == "3" for b in brackets)


def test_f06_pickup_is_not_padded():
    js = build_jianpu(cases(load("f06"))[0])
    first = js.measure_list[0]
    assert first.pickup and first.beats == 1.0
    total = sum(e.beats for e in js.events if e.measure == first.number)
    assert abs(total - 1.0) < 1e-9


def test_f11_minor_spelling():
    fixture = load("f11")
    natural, harmonic, e_minor = cases(fixture)
    js = build_jianpu(natural)
    assert js.key_label == "C"
    assert [e.degree for e in js.events] == ["6", "7", "1", "2", "3", "4", "5", "6"]
    js_h = build_jianpu(harmonic)
    leading = next(e for e in js_h.events if e.midi == 80)
    assert (leading.degree, leading.acc) == ("5", "#")     # #5, never b6
    js_e = build_jianpu(e_minor)
    assert js_e.key_label == "G" and js_e.tonic_pc == 7
    d_sharp = next(e for e in js_e.events if e.midi == 75)
    assert (d_sharp.degree, d_sharp.acc) == ("5", "#")


def test_f10_key_labels():
    labels = [build_jianpu(case).key_label for case in cases(load("f10"))]
    assert labels == ["G", "F", "bB"]
    metas = [layout_all(build_jianpu(case))[0]["meta"]["key_label"]
             for case in cases(load("f10"))]
    assert metas == ["1=G", "1=F", "1=bB"]


def test_f12_multipage():
    js = build_jianpu(cases(load("f12"))[0])
    assert len(js.measure_list) == 200
    pages = layout_all(js)
    assert len(pages) >= 2
    total_hits = sum(len(page["hitboxes"]) for page in pages)
    assert total_hits == len(js.events)


@pytest.mark.parametrize("name", SINGLE_CASE_GOLDEN)
def test_golden_svg(name):
    golden = (GOLDEN / f"{name}.svg")
    assert golden.exists(), f"missing golden {golden.name}; run update_golden.py"
    js = build_jianpu(cases(load(name))[0])
    assert to_svg(js) == golden.read_text(encoding="utf-8")


def test_f12_golden_metadata():
    golden = GOLDEN / "f12.json"
    assert golden.exists(), "missing f12.json golden; run update_golden.py"
    expected = json.loads(golden.read_text(encoding="utf-8"))
    js = build_jianpu(cases(load("f12"))[0])
    pages = layout_all(js)
    svg = to_svg(js)
    assert expected["events"] == len(js.events)
    assert expected["measures"] == len(js.measure_list)
    assert expected["pages"] == len(pages)
    assert expected["hitboxes"] == sum(len(p["hitboxes"]) for p in pages)
    assert expected["page1_sha256"] == hashlib.sha256(
        svg.encode("utf-8")).hexdigest()


def test_independent_html_references():
    refs = sorted((FIXTURE_DIR / "reference").glob("*.html"))
    assert len(refs) >= 2, "need 2 independent HTML/CSS reference figures"
    for ref in refs:
        text = ref.read_text(encoding="utf-8")
        assert "<style" in text
        assert "jianpu.ir" not in text and "engine.jianpu" not in text
        assert any(digit in text for digit in "1234567")
    # optional rasterisations produced from those HTML files
    for ref in refs:
        png = ref.with_suffix(".png")
        if png.exists():
            header = png.read_bytes()[:8]
            assert header == b"\x89PNG\r\n\x1a\n"
