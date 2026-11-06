"""Seam 4: transpose engine + key adaptation suggestions (golden T1)."""
from engine.pipeline import Options, convert
from engine.tables import KEY_NAMES
from engine.transpose import (key_label, suggest_key_adaptation, tonic_pc,
                              transposed_key)
from helpers import musicxml, TWINKLE_C


class TestTransposedKey:
    def test_c_to_deff(self):
        assert transposed_key(0, 2) == 2
        assert transposed_key(0, 4) == 4
        assert transposed_key(0, 5) == -1
        assert transposed_key(2, -2) == 0

    def test_key_labels(self):
        assert key_label(2) == "D（2#）"
        assert key_label(-1) == "F（1b）"
        assert key_label(0) == "C（无升降号）"
        assert key_label(0, "minor") == "Am（无升降号）"
        assert key_label(1, "minor") == "Em（1#）"

    def test_tonic_pc(self):
        assert tonic_pc(0, "major") == 0
        assert tonic_pc(0, "minor") == 9
        assert tonic_pc(2, "major") == 2


class TestTransposePipeline:
    def test_t1_twinkle_c_to_d(self):
        r = convert(musicxml([TWINKLE_C]), "musicxml",
                    Options(backend="chromatic", transpose_semitones=2))
        assert r.key_label == "D（2#）"
        assert r.note_names[0] == "D4"
        assert r.note_names[2] == "A4"
        assert r.tabs[0] == "1D"
        assert r.tabs[2] == "3D"

    def test_i1_satisfied(self):
        from engine.verify import invariant_i1
        original = [m for m, _, _ in TWINKLE_C]
        r = convert(musicxml([TWINKLE_C]), "musicxml",
                    Options(backend="chromatic", transpose_semitones=2))
        assert invariant_i1(original, [n.midi for n in r.melody], 2)

    def test_transpose_then_diatonic(self):
        r = convert(musicxml([TWINKLE_C]), "musicxml",
                    Options(backend="diatonic", transpose_semitones=2))
        assert r.note_names[0] == "D4"
        assert r.tabs[0] == "1d"


class TestKeyAdaptationSuggestions:
    def _d_major_melody(self):
        return [(62, i, 1) for i in range(8)] + [66, 71, 73, 74]

    def test_suggests_d_harp_first(self):
        melody = [(62, i * 1.0, 1.0) for i in range(8)]
        melody += [(66, 8.0, 1.0), (71, 9.0, 1.0), (73, 10.0, 1.0), (74, 11.0, 1.0)]
        from engine.model import Note
        notes = [Note(midi=m, start=s, duration=d, measure=1) for m, s, d in melody]
        out = suggest_key_adaptation(notes, tune_fifths=2)
        assert "D 调琴 第 1 把位" in out[0]
        assert "第 2 把位" in " ".join(out)

    def test_c_major_no_suggestion_when_playable(self):
        from engine.model import Note
        notes = [Note(midi=m, start=i, duration=1.0, measure=1)
                 for i, m in enumerate([60, 62, 64, 65, 67, 69, 71, 72])]
        out = suggest_key_adaptation(notes, tune_fifths=0)
        assert out[0] == "C 调琴 第 1 把位（琴键即调）：弯音 2 处，缺音 0"
