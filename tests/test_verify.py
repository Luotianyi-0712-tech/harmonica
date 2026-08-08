"""Seam 5: invariants I1-I4 and result verification."""
from engine.pipeline import Options, convert
from engine.verify import (invariant_i1, invariant_i2, invariant_i3, invariant_i4,
                           verify)
from helpers import musicxml, TWINKLE_C


class TestInvariants:
    def test_i1(self):
        assert invariant_i1([60, 62, 64], [62, 64, 66], 2)
        assert not invariant_i1([60, 62, 64], [62, 65, 66], 2)
        assert not invariant_i1([60, 62], [62, 64, 66], 2)

    def test_i2(self):
        assert invariant_i2(60, 72)
        assert invariant_i2(94, 70)
        assert not invariant_i2(60, 61)

    def test_i3_clean(self):
        assert invariant_i3() == []


class TestVerify:
    def test_chromatic_result_clean(self):
        r = convert(musicxml([TWINKLE_C]), "musicxml", Options())
        assert verify(r) == []

    def test_diatonic_bend_result_clean(self):
        r = convert(musicxml([[(61, 0, 1)]]), "musicxml",
                    Options(backend="diatonic"))
        assert verify(r) == []

    def test_tremolo_substitution_result_clean(self):
        r = convert(musicxml([[(73, 0, 1)]]), "musicxml",
                    Options(backend="tremolo"))
        assert verify(r) == []

    def test_transposed_result_clean_with_i1(self):
        original = [m for m, _, _ in TWINKLE_C]
        r = convert(musicxml([TWINKLE_C]), "musicxml",
                    Options(backend="chromatic", transpose_semitones=2))
        assert verify(r, original, [n.midi for n in r.melody], 2) == []

    def test_i4_catches_orphan_bend(self):
        r = convert(musicxml([[(61, 0, 1)]]), "musicxml",
                    Options(backend="diatonic"))
        r.bends = []
        violations = invariant_i4(r)
        assert violations
