"""v2 jianpu tests: minor convention, octave base, ties, triplets, exports."""
from engine.jianpu import (PitchContext, degree_of, from_melody, from_notes,
                           layout, layout_all, to_pdf, to_png, to_svg)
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


# ---------------------------------------------------------------- v2 review
def _quarter_melody(count=8, midi=60, meter="4/4"):
    return [Note(midi, i * 1.0, 1.0) for i in range(count)]


def test_triplet_auto_detected_without_note_tuplet():
    """MIDI/ABC have no tuplet metadata: 3 equal 1/3 notes must be recognised."""
    melody = [Note(60, 0, 1 / 3), Note(62, 1 / 3, 1 / 3),
              Note(64, 2 / 3, 1 / 3), Note(65, 1, 3)]
    js = from_melody(melody, 0, meter="4/4", key_label="C")
    triplets = [e for e in js.events if e.tuplet]
    assert len(triplets) == 3
    assert all(e.tuplet == (3, 2) for e in triplets)
    assert abs(sum(e.beats for e in triplets) - 1.0) < 1e-9
    assert not js.warnings
    doc = layout(js)
    brackets = [i for i in doc["items"] if i["type"] == "tuplet"]
    assert brackets and all(i["text"] == "3" for i in brackets)


def test_minor_relative_major_and_sharp_five():
    # A minor -> 1=C, 6 is tonic; harmonic leading tone is #5, never b6.
    melody = [Note(m, i, 1) for i, m in enumerate([69, 71, 72, 74, 76, 77, 79, 80])]
    js = from_melody(melody, 0, mode="minor", meter="4/4", key_label="C")
    pitched = [e for e in js.events if not e.is_rest]
    assert [e.degree for e in pitched] == ["6", "7", "1", "2", "3", "4", "5", "5"]
    assert (pitched[-1].degree, pitched[-1].acc) == ("5", "#")
    assert js.key_label == "C"
    assert layout(js)["meta"]["key_label"] == "1=C"

    # E minor: relative major G -> 1=G, D# is #5.
    e_minor = [Note(64, 0, 1), Note(67, 1, 1), Note(75, 2, 1)]
    js2 = from_melody(e_minor, 7, mode="minor", meter="4/4")
    assert js2.key_label == "G"
    assert layout(js2)["meta"]["key_label"] == "1=G"
    d = [e for e in js2.events if e.midi == 75][0]
    assert (d.degree, d.acc) == ("5", "#")


def test_key_label_flat_prefix():
    melody = [Note(70, i, 1) for i in range(8)]
    js = from_melody(melody, 10, key_label="Bb", meter="4/4")
    assert layout(js)["meta"]["key_label"] == "1=bB"


def test_6_8_measure_grid_natural_last_line():
    """6/8 uses 3-beat bars; the last line keeps natural widths (not stretched)."""
    melody = [Note(67 + i, i * 1.5, 1.5) for i in range(6)]
    js = from_melody(melody, 7, key_label="G", meter="6/8")
    assert [m.beats for m in js.measure_list] == [3.0, 3.0, 3.0]
    assert all(abs(sum(e.beats for e in js.events if e.measure == m.number)
                   - m.beats) < 1e-9 for m in js.measure_list)
    doc = layout(js)
    barlines = [i for i in doc["items"] if i["type"] == "barline"]
    assert len(barlines) == 3
    xs = [b["x"] for b in barlines]
    assert xs == sorted(xs)
    assert barlines[-1]["style"] == "end"
    # natural packing: 3 sparse 6/8 bars do not stretch to the right margin
    assert xs[-1] < 2480 - 236 - 100
    hits = sorted(doc["hitboxes"], key=lambda h: h["x"])
    assert all(hits[i + 1]["x"] >= hits[i]["x"] + hits[i]["w"] - 2
               for i in range(len(hits) - 1))


def test_barline_and_ending_fields_from_score():
    from engine.model import Measure, Score, Voice
    from engine.jianpu import from_score
    score = Score(title="终止线", meter="4/4", tempo=100)
    score.voices = [Voice("melody", _quarter_melody(12))]
    score.measures = [Measure(1, 0, 4), Measure(2, 4, 4, barline="double"),
                      Measure(3, 8, 4, barline="repeat_end", ending=2)]
    js = from_score(score, 0)
    by_m = {m: [e for e in js.events if e.measure == m] for m in (1, 2, 3)}
    assert by_m[1][0].barline == "single"
    assert by_m[2][-1].barline == "double"
    assert by_m[3][-1].barline == "repeat_end"
    assert by_m[3][-1].ending == 2
    styles = [i["style"] for i in layout(js)["items"] if i["type"] == "barline"]
    # explicit bar-line overrides win (the fixture ends with repeat_end, not end)
    assert "double" in styles and "repeat_end" in styles


def test_cross_line_tie_draws_flat_lines():
    # 60 bars: natural packing puts 5 bars per line, so M5 last -> M6 first
    # crosses a line.  The continuation must be a flat line on both lines.
    melody = _quarter_melody(240)
    melody[19].tie_to_next = True
    melody[20].tie_from_prev = True
    js = from_melody(melody, 0, meter="4/4", key_label="C")
    tied = [e for e in js.events if e.tie_to_next or e.tie_from_prev]
    assert len(tied) == 2 and tied[0].measure != tied[1].measure
    pages = layout_all(js)
    ties = [i for page in pages for i in page["items"]
            if i.get("class") == "tie" and i["type"] == "line"]
    assert any(i["x2"] >= 2244 - 0.5 for i in ties)   # leaves the first line
    assert any(i["x1"] <= 236 + 0.5 for i in ties)    # re-enters the next line


def test_header_alignment_and_page_number():
    js = from_melody(_quarter_melody(240), 0, title="标题", composer="词曲",
                     key_label="C", meter="4/4")
    items = layout(js)["items"]
    texts = {(i["text"], i["class"]): i for i in items if i["type"] == "text"}
    composer = next(i for i in items if i["type"] == "text" and i["text"] == "词曲")
    assert composer["anchor"] == "end"
    page = next(i for i in items if i["type"] == "text" and "页" in i["text"])
    assert page["anchor"] == "end"
    title = next(i for i in items if i["type"] == "text" and i["text"] == "标题")
    assert title["anchor"] == "middle"


def test_beams_connect_notes_and_low_dots_below_beams():
    melody = [Note(60, 0, 0.5), Note(62, 0.5, 0.5),
              Note(48, 1, 0.5), Note(50, 1.5, 0.5)]
    js = from_melody(melody, 0, meter="4/4", key_label="C")
    doc = layout(js)
    beams = [i for i in doc["items"] if i.get("class") == "beam"]
    assert len(beams) >= 2
    assert any(abs(i["x2"] - i["x1"]) > 40 for i in beams)
    # C3 is two octaves below the C4 reference -> low dots, below the beams.
    low = [e for e in js.events if e.midi in (48, 50) and e.oct < 0]
    assert low and all(e.underlines > 0 for e in low)
    beam_y = max(i["y1"] for i in beams)
    dots = [i for i in doc["items"] if i["type"] == "dot" and i["class"] == "octave"]
    assert dots and min(i["cy"] for i in dots) > beam_y


def test_layout_has_no_nan_or_negative_sizes():
    js = from_melody(_quarter_melody(30), 0, meter="4/4", key_label="C")
    pages = layout(js), 
    doc = pages[0]
    import math
    for item in doc["items"]:
        for key in ("x", "y", "cx", "cy", "x1", "y1", "x2", "y2", "r"):
            if key in item:
                assert math.isfinite(item[key]), item
        assert item.get("width", 0) >= 0
        assert item.get("size", 0) >= 0
    for h in doc["hitboxes"]:
        assert h["w"] > 0 and h["h"] > 0


def test_export_formats_and_dpi():
    from io import BytesIO
    from PIL import Image
    js = from_melody(_quarter_melody(8), 0, title="导出测试", key_label="C")
    png = to_png(js)
    img = Image.open(BytesIO(png))
    assert img.size == (2480, 3508)
    assert abs(img.info.get("dpi", (0, 0))[0] - 300) < 1
    pdf = to_pdf(js)
    from pypdf import PdfReader
    assert len(PdfReader(BytesIO(pdf)).pages) == 1
    svg = to_svg(js)
    assert 'viewBox="0 0 2480 3508"' in svg
    assert "导出测试" in svg


def test_multipage_pdf_and_pages_meta():
    # Natural-width packing: 60 bars at 5-6 bars/line -> 12 rows -> 2 pages.
    js = from_melody(_quarter_melody(240), 0, meter="4/4", title="60 小节")
    pages = layout_all(js)
    assert len(pages) >= 2
    assert pages[0]["meta"]["pages"] == len(pages)
    from pypdf import PdfReader
    from io import BytesIO
    assert len(PdfReader(BytesIO(to_pdf(js))).pages) == len(pages)
