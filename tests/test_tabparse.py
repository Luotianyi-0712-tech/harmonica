"""Seam: tab/note-name parser + MIDI export (ticket 11)."""
import pytest

from engine.export import export_midi
from engine.model import EngineError, Note
from engine.parsing import midi as midi_parser
from engine.tabparse import parse_tab


class TestParseTabTenHole:
    def test_natural_notes(self):
        notes = parse_tab("1b 2d 3d 4b 5d 6b 7d 8b 9d 10b")
        assert [n.midi for n in notes] == [60, 67, 71, 72, 77, 79, 83, 88, 89, 96]

    def test_bends(self):
        notes = parse_tab("3d-1 3d-2 3d-3 2d-1 2d-2 1d-1 10b-1")
        assert [n.midi for n in notes] == [70, 69, 68, 66, 65, 61, 95]

    def test_ob_overblow(self):
        notes = parse_tab("OB4 OB5")
        assert [n.midi for n in notes] == [75, 78]

    def test_aliases(self):
        assert [n.midi for n in parse_tab("-3b")] == [70]
        assert [n.midi for n in parse_tab("3'")] == [70]
        assert [n.midi for n in parse_tab("3''")] == [69]
        assert [n.midi for n in parse_tab("3'''")] == [68]

    def test_bar_lines_ignored(self):
        notes = parse_tab("1b 2d | 3d 4b")
        assert [n.midi for n in notes] == [60, 67, 71, 72]

    def test_unknown_token_error_with_position(self):
        with pytest.raises(EngineError) as ei:
            parse_tab("1b 9x 3d")
        assert ei.value.code == "ERR_FORMAT"
        assert "9x" in str(ei.value)
        assert "第 2 个" in str(ei.value)


class TestParseTabChromatic:
    def test_positions(self):
        notes = parse_tab("1B 1D 2B 2D 4B 10B 10Bs 12D")
        assert [n.midi for n in notes] == [60, 62, 64, 65, 72, 96, 97, 95]

    def test_slide_notes(self):
        notes = parse_tab("1Bs 1Ds 4Bs 11B 12Bs")
        assert [n.midi for n in notes] == [61, 63, 73, 100, 104]


class TestParseNoteNames:
    def test_names(self):
        notes = parse_tab("C4 D4 E4 F#4 Bb4 C5", fmt="note-names")
        assert [n.midi for n in notes] == [60, 62, 64, 66, 70, 72]

    def test_auto_detects_note_names(self):
        notes = parse_tab("C4 D4 E4")
        assert [n.midi for n in notes] == [60, 62, 64]

    def test_starts_and_durations(self):
        notes = parse_tab("1b 2d 3d")
        assert [n.start for n in notes] == [0.0, 1.0, 2.0]
        assert all(n.duration == 1.0 for n in notes)

    def test_empty_input(self):
        with pytest.raises(EngineError):
            parse_tab("   ")

    def test_bad_format_name(self):
        with pytest.raises(EngineError):
            parse_tab("1b", fmt="xml")


class TestExportMidi:
    def _roundtrip(self, notes):
        raw = export_midi(notes, fifths=2, meter=(3, 4))
        return midi_parser.parse(raw)

    def test_roundtrip_pitches_and_durations(self):
        notes = [Note(midi=60, start=0.0, duration=1.0),
                 Note(midi=62, start=1.0, duration=2.0),
                 Note(midi=64, start=3.0, duration=0.5)]
        score = self._roundtrip(notes)
        parsed = score.voices[0].notes
        assert [n.midi for n in parsed] == [60, 62, 64]
        assert [n.duration for n in parsed] == [1.0, 2.0, 0.5]
        assert [n.start for n in parsed] == [0.0, 1.0, 3.0]
        assert score.fifths == 2
        assert score.meter == "3/4"

    def test_header_structure(self):
        raw = export_midi([])
        assert raw[:4] == b"MThd"
        assert b"MTrk" in raw

    def test_empty_notes(self):
        raw = export_midi([])
        assert raw[:4] == b"MThd"
        assert b"MTrk" in raw
