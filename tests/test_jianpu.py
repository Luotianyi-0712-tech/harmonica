"""Seam: jianpu IR + SVG rendering (Score -> events -> image)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from engine.jianpu import degree_of, from_notes, from_score, notate, to_svg  # noqa: E402
from engine.model import Note  # noqa: E402
from helpers import TWINKLE_C, musicxml  # noqa: E402
from engine.parsing.musicxml import parse  # noqa: E402


class TestNotate:
    def test_quarter(self):
        assert notate(1.0) == (0, 0, 0)

    def test_half_and_whole(self):
        assert notate(2.0) == (0, 1, 0)
        assert notate(4.0) == (0, 3, 0)

    def test_eighth_and_sixteenth(self):
        assert notate(0.5) == (1, 0, 0)
        assert notate(0.25) == (2, 0, 0)

    def test_dotted(self):
        assert notate(1.5) == (0, 0, 1)   # dotted quarter
        assert notate(0.75) == (1, 0, 1)  # dotted eighth


class TestDegree:
    def test_tonic_and_scale(self):
        # C major: C=1, D=2, E=3 ... B=7
        assert degree_of(60, 0)[0] == "1"
        assert degree_of(62, 0)[0] == "2"
        assert degree_of(71, 0)[0] == "7"

    def test_octave_layer(self):
        assert degree_of(60, 0)[1] == 0   # C4
        assert degree_of(72, 0)[1] == 1   # C5 one octave up
        assert degree_of(48, 0)[1] == -1  # C3 one octave down

    def test_accidental(self):
        assert degree_of(61, 0)[2] in ("b", "#")  # C#4/Db4


class TestFromNotes:
    def test_simple_stream(self):
        notes = [Note(midi=60, start=0, duration=1.0),
                 Note(midi=64, start=1, duration=1.0)]
        s = from_notes(notes, 0, meter="4/4")
        assert [e.degree for e in s.events][:2] == ["1", "3"]
        assert not s.warnings

    def test_rests_fill_measure(self):
        # one quarter note then a gap -> rest padding keeps beats = 4
        notes = [Note(midi=60, start=0, duration=1.0)]
        s = from_notes(notes, 0, meter="4/4")
        total = sum(e.beats for e in s.events)
        assert abs(total - 4.0) < 1e-6
        assert any(e.is_rest for e in s.events)

    def test_beam_groups_assigned(self):
        notes = [Note(midi=60, start=0, duration=0.5),
                 Note(midi=62, start=0.5, duration=0.5)]
        s = from_notes(notes, 0, meter="4/4")
        beamed = [e for e in s.events if e.underlines > 0]
        assert beamed and beamed[0].beam_group == beamed[1].beam_group


class TestFromScore:
    def test_roundtrip_musicxml(self):
        score = parse(musicxml([TWINKLE_C]))
        js = from_score(score, 0)
        assert js.tonic_pc == 0
        assert js.meter == "4/4"
        # first note of Twinkle is C -> degree 1
        assert js.events[0].degree == "1"
        # v2 builds the real measure table; the old "m1 beats=16" warning is
        # exactly the bug this layer fixes.
        assert not any("m1 beats=16" in w for w in js.warnings)
        assert js.measure_list
        first = [e for e in js.events if e.measure == js.measure_list[0].number]
        assert abs(sum(e.beats for e in first) - js.measure_list[0].beats) < 1e-6


class TestRender:
    def test_svg_is_valid_and_contains_digits(self):
        notes = [Note(midi=60, start=0, duration=1.0),
                 Note(midi=62, start=1, duration=0.5),
                 Note(midi=64, start=1.5, duration=0.5),
                 Note(midi=67, start=2, duration=2.0)]
        s = from_notes(notes, 0, title="Demo", key_label="C（0）")
        svg = to_svg(s)
        assert svg.lstrip().startswith("<svg")
        assert svg.rstrip().endswith("</svg>")
        assert ">1<" in svg  # the tonic digit
        assert "Demo" in svg

    def test_empty_score_renders(self):
        s = from_notes([], 0, title="Empty")
        svg = to_svg(s)
        assert svg.startswith("<svg")
