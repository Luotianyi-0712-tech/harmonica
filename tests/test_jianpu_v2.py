"""v2 jianpu tests: minor convention, octave base, ties, triplets, exports."""
from engine.jianpu import (PitchContext, degree_of, from_melody, from_notes,
                           layout, to_pdf, to_png, to_svg)
from engine.keys import jianpu_tonic_pc
from engine.model import Note


def test_minor_uses_relative_major_and_sharp_five():
    # A minor: A=6, C=1, G#=#5 (not b6)
    assert degree_of(69, 0, mode="minor")[0] == "6"
    assert degree_of(72, 0, mode="minor")[0] == "1"
    d, octv, acc = degree_of(80, 0, mode="minor")
    assert (d, acc) == ("5", "#")
    assert jianpu_tonic_pc(0, "minor") == 0
    assert jianpu_tonic_pc(1, "minor") == 7


def test_auto_octave_keeps_common_melody_plain():
    melody = [Note(m, i, 1) for i, m in enumerate([60, 62, 64, 65, 67])]
    ctx = PitchContext.auto(melody, 0)
    assert ctx.ref_midi == 60
    js = from_melody(melody, 0, key_label="C")
    assert all(e.oct == 0 for e in js.events if not e.is_rest)


def test_measure_sums_and_rests():
    melody = [Note(60, 0, 1), Note(64, 3, 1)]
    js = from_melody(melody, 0, meter="4/4", key_label="C")
    assert sum(e.beats for e in js.events if e.measure == 1) == 4
    assert any(e.is_rest for e in js.events)


def test_long_note_splits_at_barline_with_tie():
    melody = [Note(60, 3.5, 2.0)]
    js = from_melody(melody, 0, meter="4/4", key_label="C")
    first = [e for e in js.events if e.measure == 1 and not e.is_rest]
    second = [e for e in js.events if e.measure == 2 and not e.is_rest]
    assert first and second
    assert first[-1].tie_to_next
    assert second[0].tie_from_prev


def test_triplet_marks_and_duration():
    melody = [Note(60, 0, 1 / 3, tuplet=(3, 2)), Note(62, 1 / 3, 1 / 3, tuplet=(3, 2)),
              Note(64, 2 / 3, 1 / 3, tuplet=(3, 2)), Note(65, 1, 3)]
    js = from_melody(melody, 0, meter="4/4", key_label="C")
    triplets = [e for e in js.events if e.tuplet]
    assert len(triplets) == 3
    assert all(e.tuplet == (3, 2) for e in triplets)
    assert abs(sum(e.beats for e in triplets) - 1.0) < 1e-9
    assert sum(e.beats for e in js.events if e.measure == 1) == 4


def test_layout_hitboxes_and_exports():
    melody = [Note(60, i, 1) for i in range(8)]
    js = from_melody(melody, 0, meter="4/4", key_label="C", title="测试")
    doc = layout(js)
    assert doc["page"]["width"] == 2480 and doc["page"]["height"] == 3508
    assert len(doc["hitboxes"]) == 8
    assert all("event_index" in h for h in doc["hitboxes"])
    svg = to_svg(doc)
    assert svg.startswith("<svg") and "测试" in svg
    png = to_png(doc)
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    pdf = to_pdf(js)
    assert pdf[:4] == b"%PDF"


def test_rests_do_not_use_dashes():
    js = from_notes([Note(60, 0, 1)], 0, meter="4/4")
    rests = [e for e in js.events if e.is_rest]
    assert rests
    assert all(e.dashes == 0 for e in rests)
