"""Seam 3 (diatonic backend): golden cases T2/T3/T4/T5/T7 + key adaptation."""
from engine.pipeline import Options, convert
from engine.verify import invariant_i2
from helpers import musicxml


def _d(midis, **opts):
    return convert(musicxml([[tuple(m) for m in midis]], fifths=opts.pop("fifths", 0)),
                   "musicxml", Options(backend="diatonic", **opts))


class TestDiatonicGolden:
    def test_t2_happy_birthday_zero_bends(self):
        melody = [(79, 0, 1), (79, 1, 1), (81, 2, 1), (79, 3, 1), (84, 4, 1), (83, 5, 2)]
        r = _d(melody)
        assert r.bends == []
        assert r.substitutions == []
        assert r.tabs == ["6b", "6b", "6d", "6b", "7b", "7d"]

    def test_a4_in_low_register_is_a_bend(self):
        r = _d([(67, 0, 1), (69, 1, 1)])
        assert r.tabs == ["2d", "3d-2"]
        assert len(r.bends) == 1

    def test_t3_csharp4_draw_bend(self):
        r = _d([(61, 0, 1), (62, 1, 1)])
        assert r.tabs == ["1d-1", "1d"]
        assert len(r.bends) == 1
        assert r.bends[0].tab == "1d-1"
        assert r.bends[0].technique == "L1"

    def test_t4_dsharp5_shifts_to_dsharp6(self):
        r = _d([(75, 0, 1), (76, 1, 1)])
        assert r.note_names[0] == "D#6"
        assert r.tabs[0] == "8b-1"
        assert any(d.action == "octave_shift" for d in r.decompositions)

    def test_t5_fsharp5_shifts_up(self):
        r = _d([(78, 0, 1)])
        assert r.note_names[0] == "F#6"
        assert r.tabs[0] == "9b-1"

    def test_t7_a_sharp6_shifts_down(self):
        r = _d([(94, 0, 1)])
        assert r.note_names[0] == "A#5"
        assert r.tabs[0] == "7d-1"
        assert invariant_i2(94, 82)

    def test_overblow_off_by_default(self):
        r = _d([(75, 0, 1)])
        assert "OB4" not in r.tabs
        assert r.tabs[0] == "8b-1"

    def test_l1_bend_level_config(self):
        r = _d([(82, 0, 1)], bend_level="L1")
        assert r.note_names[0] == "A#4"
        assert r.tabs[0] == "3d-1"
        r2 = _d([(82, 0, 1)], bend_level="L2")
        assert r2.tabs[0] == "7d-1"

    def test_l2_only_bend_reported(self):
        r = _d([(82, 0, 1)], bend_level="L2")
        assert r.bends[0].technique == "L2"

    def test_dsharp4_two_octave_shift(self):
        r = _d([(63, 0, 1)])
        assert r.note_names[0] == "D#6"
        assert r.tabs[0] == "8b-1"


class TestKeyAdaptation:
    def test_suggest_adaptation_feature(self):
        melody = [(60, 0, 1), (62, 1, 1), (64, 2, 1), (65, 3, 1), (67, 4, 1),
                  (69, 5, 1), (71, 6, 1), (72, 7, 1)]
        r = _d(melody, suggest_adaptation=True)
        assert r.suggestions
        assert "C 调琴 第 1 把位（琴键即调）：弯音 2 处，缺音 0" == r.suggestions[0]

    def test_no_suggestions_without_flag(self):
        melody = [(60, 0, 1), (62, 1, 1), (64, 2, 1), (65, 3, 1)]
        r = _d(melody)
        assert r.suggestions == []

    def test_d_major_on_d_harp_same_fingering(self):
        melody = [(62, 0, 1), (64, 1, 1), (66, 2, 1), (67, 3, 1), (69, 4, 1),
                  (71, 5, 1), (73, 6, 1), (74, 7, 1)]
        r = _d(melody, apply_key_adaptation="D", fifths=2)
        assert r.tabs == ["1b", "1d", "2b", "2d-2", "2d", "3d-2", "3d", "4b"]
        assert r.note_names == ["D4", "E4", "F#4", "G4", "A4", "B4", "C#5", "D5"]
        assert "按 D 调琴照吹" in r.harp_note

    def test_pitch_unchanged_under_adaptation(self):
        melody = [(62, 0, 1), (67, 1, 1)]
        r = _d(melody, apply_key_adaptation="D", fifths=2)
        assert r.note_names == ["D4", "G4"]
