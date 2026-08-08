"""Seam 3: end-to-end conversion (golden cases T2/T6/T8/T10 at the pipeline)."""
import pytest

from engine.model import EngineError, ERR_NO_VOICES
from engine.pipeline import Options, convert
from helpers import abc, musicxml, TWINKLE_C


def _convert(midis, backend="chromatic", fifths=0, **opts):
    return convert(musicxml([[tuple(m) for m in midis]], fifths=fifths), "musicxml",
                   Options(backend=backend, **opts))


class TestChromaticPipeline:
    def test_happy_birthday_no_bends(self):
        melody = [(67, 0, 1), (67, 1, 1), (69, 2, 1), (67, 3, 1), (72, 4, 1), (71, 5, 2)]
        r = _convert(melody)
        assert r.tabs == ["3B", "3B", "3D", "3B", "4B", "4D"]
        assert r.note_names == ["G4", "G4", "A4", "G4", "C5", "B4"]
        assert r.bends == []
        assert r.substitutions == []
        assert r.key_label.startswith("C")
        assert r.harp_note == "基准琴：12 孔 C 调半音阶"

    def test_twinkle_fixture(self):
        r = convert(musicxml([TWINKLE_C]), "musicxml", Options())
        assert len(r.tabs) == 14
        assert r.tabs[0] == "1B"
        assert r.tabs[6] == "3B"

    def test_below_c4_shifts_up_octave(self):
        r = _convert([(48, 0, 1), (52, 1, 1), (55, 2, 1)])
        assert r.tabs == ["1B", "2B", "3B"]
        assert r.note_names == ["C4", "E4", "G4"]
        assert len([d for d in r.decompositions if d.action == "octave_shift"]) == 3

    def test_extended_notes_above_c7(self):
        r = _convert([(100, 0, 1), (98, 1, 1)])
        assert r.tabs[0] == "11B"
        assert r.tabs[1] == "9D"
        assert r.note_names[1] == "D6"

    def test_empty_score_raises(self):
        with pytest.raises(EngineError) as ei:
            convert(musicxml([[]]), "musicxml", Options())
        assert ei.value.code == ERR_NO_VOICES


class TestMultiVoice:
    def test_highest_voice_is_melody(self):
        parts = [[(60, 0, 1), (62, 1, 1)], [(72, 0, 1), (74, 1, 1)]]
        r = convert(musicxml(parts), "musicxml", Options())
        assert r.note_names == ["C5", "D5"]
        assert any(d.action == "accompaniment_skipped" for d in r.decompositions)

    def test_low_bass_voice_dropped(self):
        parts = [[(72, 0, 1), (74, 1, 1)], [(36, 0, 1), (38, 1, 1)]]
        r = convert(musicxml(parts), "musicxml", Options())
        assert r.note_names == ["C5", "D5"]
        assert any(d.action == "low_voice_dropped" for d in r.decompositions)

    def test_chord_collapse_in_melody_voice(self):
        parts = [[(72, 0, 1), (76, 0, 1), (79, 0, 1), (72, 1, 1)]]
        r = convert(musicxml(parts), "musicxml", Options())
        assert r.note_names == ["G5", "C5"]
        assert any(d.action == "chord_collapsed" for d in r.decompositions)

    def test_chord_labels(self):
        parts = [[(72, 0, 1), (76, 0, 1), (72, 1, 1)], [(48, 0, 1), (55, 1, 1)]]
        r = convert(musicxml(parts), "musicxml", Options())
        labels = dict(r.chord_labels)
        assert labels[0.0] == "C"

    def test_chosen_voice_override(self):
        parts = [[(60, 0, 1)], [(72, 0, 1)]]
        r = convert(musicxml(parts), "musicxml", Options(chosen_voice=0))
        assert r.note_names == ["C4"]

    def test_include_accompaniment(self):
        parts = [[(72, 0, 1), (74, 1, 1)], [(64, 0, 1), (67, 1, 1)]]
        r = convert(musicxml(parts), "musicxml",
                    Options(include_accompaniment=True))
        assert r.note_names == ["E4", "C5", "G4", "D5"]
        assert not any(d.action == "accompaniment_skipped" for d in r.decompositions)
        r2 = convert(musicxml(parts), "musicxml", Options())
        assert r2.note_names == ["C5", "D5"]


class TestAbcInput:
    def test_abc_roundtrip(self):
        src = abc("X:1\nT:Twinkle\nM:4/4\nL:1/4\nK:C", "C C G G A A G2")
        r = convert(src, "abc", Options())
        assert r.note_names[:2] == ["C4", "C4"]
        assert r.key_label.startswith("C")
