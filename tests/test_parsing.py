"""Seam 2: score parsing."""
import pytest

from engine.model import EngineError, ERR_NO_VOICES
from engine.parsing import parse_input
from helpers import abc, midi_bytes, musicxml, TWINKLE_C


class TestMusicXML:
    def test_simple_notes(self):
        score = parse_input(musicxml([[(60, 0, 1), (62, 1, 1), (64, 2, 1), (65, 3, 1)]]), "musicxml")
        assert len(score.voices) == 1
        notes = score.voices[0].notes
        assert [n.midi for n in notes] == [60, 62, 64, 65]
        assert [n.start for n in notes] == [0.0, 1.0, 2.0, 3.0]
        assert [n.duration for n in notes] == [1.0] * 4
        assert score.fifths == 0

    def test_key_and_meter(self):
        score = parse_input(musicxml([[(60, 0, 1)]], fifths=2, mode="major", meter="3/4"), "musicxml")
        assert score.fifths == 2
        assert score.meter == "3/4"

    def test_chord_same_start(self):
        score = parse_input(musicxml([[(60, 0, 1), (64, 0, 1), (67, 0, 1), (72, 1, 1)]]), "musicxml")
        notes = score.voices[0].notes
        assert [n.start for n in notes] == [0.0, 0.0, 0.0, 1.0]
        assert [n.midi for n in notes] == [60, 64, 67, 72]

    def test_tie_merges_duration(self):
        xml = ("<score-partwise version=\"3.1\"><part-list><score-part id=\"P0\">"
               "<part-name>V</part-name></score-part></part-list><part id=\"P0\">"
               "<measure number=\"1\"><attributes><divisions>2</divisions>"
               "<key><fifths>0</fifths></key></attributes>"
               "<note><pitch><step>C</step><octave>4</octave></pitch>"
               "<duration>2</duration><voice>1</voice><tie type=\"start\"/></note>"
               "<note><pitch><step>C</step><octave>4</octave></pitch>"
               "<duration>2</duration><voice>1</voice><tie type=\"stop\"/></note>"
               "</measure></part></score-partwise>").encode()
        score = parse_input(xml, "musicxml")
        notes = score.voices[0].notes
        assert len(notes) == 1
        assert notes[0].duration == 2.0

    def test_rest_advances_position(self):
        xml = ("<score-partwise version=\"3.1\"><part-list><score-part id=\"P0\">"
               "<part-name>V</part-name></score-part></part-list><part id=\"P0\">"
               "<measure number=\"1\"><attributes><divisions>4</divisions>"
               "<key><fifths>0</fifths></key></attributes>"
               "<note><pitch><step>C</step><octave>4</octave></pitch>"
               "<duration>2</duration><voice>1</voice></note>"
               "<note><rest/><duration>2</duration><voice>1</voice></note>"
               "<note><pitch><step>E</step><octave>4</octave></pitch>"
               "<duration>2</duration><voice>1</voice></note>"
               "</measure></part></score-partwise>").encode()
        notes = parse_input(xml, "musicxml").voices[0].notes
        assert [n.start for n in notes] == [0.0, 1.0]
        assert [n.midi for n in notes] == [60, 64]

    def test_backup_rewinds_position(self):
        xml = ("<score-partwise version=\"3.1\"><part-list><score-part id=\"P0\">"
               "<part-name>V</part-name></score-part></part-list><part id=\"P0\">"
               "<measure number=\"1\"><attributes><divisions>4</divisions>"
               "<key><fifths>0</fifths></key></attributes>"
               "<note><pitch><step>C</step><octave>4</octave></pitch>"
               "<duration>4</duration><voice>1</voice></note>"
               "<backup><duration>4</duration></backup>"
               "<note><pitch><step>E</step><octave>4</octave></pitch>"
               "<duration>4</duration><voice>2</voice></note>"
               "</measure></part></score-partwise>").encode()
        score = parse_input(xml, "musicxml")
        assert len(score.voices) == 2
        assert [n.start for n in score.voices[0].notes] == [0.0]
        assert [n.start for n in score.voices[1].notes] == [0.0]

    def test_two_voices(self):
        score = parse_input(musicxml([[(60, 0, 1)], [(64, 0, 1)]]), "musicxml")
        assert len(score.voices) == 2
        assert score.voices[0].notes[0].voice_index == 0
        assert score.voices[1].notes[0].voice_index == 1

    def test_clamp_out_of_range(self):
        xml = ("<score-partwise version=\"3.1\"><part-list><score-part id=\"P0\">"
               "<part-name>V</part-name></score-part></part-list><part id=\"P0\">"
               "<measure number=\"1\"><attributes><divisions>1</divisions>"
               "<key><fifths>0</fifths></key></attributes>"
               "<note><pitch><step>C</step><octave>9</octave></pitch>"
               "<duration>1</duration><voice>1</voice></note>"
               "</measure></part></score-partwise>").encode()
        score = parse_input(xml, "musicxml")
        assert score.voices[0].notes[0].midi == 108
        assert len(score.warnings) == 1

    def test_empty_score_raises(self):
        xml = ("<score-partwise version=\"3.1\"><part-list><score-part id=\"P0\">"
               "<part-name>V</part-name></score-part></part-list>"
               "<part id=\"P0\"><measure number=\"1\"><attributes>"
               "<divisions>1</divisions><key><fifths>0</fifths></key></attributes>"
               "</measure></part></score-partwise>").encode()
        with pytest.raises(EngineError) as ei:
            parse_input(xml, "musicxml")
        assert ei.value.code == ERR_NO_VOICES


class TestMidi:
    def test_roundtrip(self):
        raw = midi_bytes([[(60, 0, 480, 0), (62, 480, 480, 0), (64, 960, 960, 0)]],
                         ppq=480, fifths=2, meter=(3, 4))
        score = parse_input(raw, "midi")
        notes = score.voices[0].notes
        assert [n.midi for n in notes] == [60, 62, 64]
        assert [n.start for n in notes] == [0.0, 1.0, 2.0]
        assert [n.duration for n in notes] == [1.0, 1.0, 2.0]
        assert score.fifths == 2
        assert score.meter == "3/4"

    def test_percussion_channel_skipped(self):
        raw = midi_bytes([[(60, 0, 480, 0)], [(36, 0, 480, 9)]])
        score = parse_input(raw, "midi")
        assert len(score.voices) == 1
        assert [n.midi for n in score.voices[0].notes] == [60]

    def test_multiple_tracks_voices(self):
        raw = midi_bytes([[(60, 0, 480, 0)], [(67, 0, 480, 1)]])
        score = parse_input(raw, "midi")
        assert len(score.voices) == 2

    def test_garbage_raises(self):
        with pytest.raises(EngineError):
            parse_input(b"not a midi file at all", "midi")


class TestAbc:
    def test_simple_scale(self):
        src = abc("X:1\nT:Scale\nM:4/4\nL:1/4\nK:C", "c d e f | g a b c'")
        score = parse_input(src, "abc")
        notes = score.voices[0].notes
        assert [n.midi for n in notes] == [60, 62, 64, 65, 67, 69, 71, 72]
        assert [n.duration for n in notes] == [1.0] * 8

    def test_default_unit_for_meter(self):
        src = abc("X:1\nM:4/4\nK:C", "C D E F")
        notes = parse_input(src, "abc").voices[0].notes
        assert [n.duration for n in notes] == [0.5] * 4

    def test_lower_upper_octave(self):
        src = abc("X:1\nL:1/4\nK:C", "C c c' C,")
        notes = parse_input(src, "abc").voices[0].notes
        assert [n.midi for n in notes] == [48, 60, 72, 36]

    def test_durations_and_divisions(self):
        src = abc("X:1\nL:1/4\nK:C", "C2 C/ C3/2 z C")
        notes = parse_input(src, "abc").voices[0].notes
        assert [n.duration for n in notes] == [2.0, 0.5, 1.5, 1.0]
        assert notes[3].start == 5.0

    def test_minor_key_signature(self):
        src = abc("X:1\nL:1/4\nK:Am", "A B c")
        score = parse_input(src, "abc")
        assert score.mode == "minor"
        assert score.fifths == 0

    def test_sharp_key(self):
        src = abc("X:1\nL:1/4\nK:D", "D E F#")
        score = parse_input(src, "abc")
        assert score.fifths == 2

    def test_accidental(self):
        src = abc("X:1\nL:1/4\nK:C", "^f")
        notes = parse_input(src, "abc").voices[0].notes
        assert notes[0].midi == 66

    def test_chord_brackets(self):
        src = abc("X:1\nL:1/4\nK:C", "[CEG] c")
        notes = parse_input(src, "abc").voices[0].notes
        assert [n.start for n in notes] == [0.0, 0.0, 0.0, 1.0]

    def test_empty_raises(self):
        with pytest.raises(EngineError) as ei:
            parse_input(abc("X:1\nK:C", ""), "abc")
        assert ei.value.code == ERR_NO_VOICES


class TestDispatch:
    def test_unknown_format(self):
        with pytest.raises(EngineError):
            parse_input(b"", "docx")

    def test_twinkle_fixture(self):
        score = parse_input(musicxml([TWINKLE_C]), "musicxml")
        assert len(score.voices[0].notes) == 14
