"""Seam 1: reachability tables and lookup API."""
from engine.lookup import lookup, which_level
from engine.tables import (
    CHROMATIC_POSITIONS,
    DIATONIC_MATRIX,
    C4,
    C7,
    tremolo_positions,
)


class TestChromatic:
    def test_known_positions(self):
        assert lookup(60, "chromatic") == "1B"
        assert lookup(72, "chromatic") == "4B"
        assert lookup(65, "chromatic") == "2D"
        assert lookup(89, "chromatic") == "10D"
        assert lookup(95, "chromatic") == "12D"
        assert lookup(96, "chromatic") == "10B"

    def test_slide_notes(self):
        assert lookup(61, "chromatic") == "1Bs"
        assert lookup(63, "chromatic") == "1Ds"
        assert lookup(68, "chromatic") == "3Bs"
        assert lookup(97, "chromatic") == "10Bs"

    def test_extended_above_c7(self):
        assert lookup(100, "chromatic") == "11B"
        assert lookup(101, "chromatic") == "11Bs"
        assert lookup(103, "chromatic") == "12B"
        assert lookup(104, "chromatic") == "12Bs"

    def test_unavailable_pitches(self):
        assert lookup(98, "chromatic") is None
        assert lookup(99, "chromatic") is None
        assert lookup(102, "chromatic") is None
        assert lookup(59, "chromatic") is None

    def test_full_c4_to_c7_covered(self):
        for m in range(C4, C7 + 1):
            assert CHROMATIC_POSITIONS[m], f"chromatic missing {m}"


class TestDiatonic:
    def test_natural_notes(self):
        assert lookup(60, "diatonic") == "1b"
        assert lookup(71, "diatonic") == "3d"
        assert lookup(72, "diatonic") == "4b"
        assert lookup(96, "diatonic") == "10b"

    def test_l1_bends(self):
        assert lookup(61, "diatonic") == "1d-1"
        assert lookup(66, "diatonic") == "2d-1"
        assert lookup(65, "diatonic") == "2d-2"
        assert lookup(68, "diatonic") == "3d-3"
        assert lookup(80, "diatonic") == "6d-1"
        assert lookup(87, "diatonic") == "8b-1"
        assert lookup(90, "diatonic") == "9b-1"
        assert lookup(95, "diatonic") == "10b-1"

    def test_l2_only_notes(self):
        assert lookup(82, "diatonic", bend_level="L1") is None
        assert lookup(82, "diatonic", bend_level="L2") == "7d-1"
        assert lookup(85, "diatonic", bend_level="L2") == "8d-1"
        assert lookup(92, "diatonic", bend_level="L2") == "10d-1"

    def test_missing_sets_match_spec(self):
        l1_missing = {m for m in range(C4, C7 + 1) if DIATONIC_MATRIX[m]["L1"] is None}
        l2_missing = {m for m in range(C4, C7 + 1) if DIATONIC_MATRIX[m]["L2"] is None}
        l3_missing = {m for m in range(C4, C7 + 1) if DIATONIC_MATRIX[m]["L3"] is None}
        assert l1_missing == {63, 75, 78, 82, 85, 92, 94}
        assert l2_missing == {63, 75, 78, 94}
        assert l3_missing == {63, 94}

    def test_overblow_default_off(self):
        assert lookup(75, "diatonic") is None
        assert lookup(75, "diatonic", overblow=True) == "OB4"
        assert lookup(78, "diatonic", overblow=True) == "OB5"
        assert which_level(75, overblow=False) is None
        assert which_level(75, overblow=True) == "L3"

    def test_bend_level_reporting(self):
        assert which_level(82) == "L2"
        assert which_level(66) == "L1"

    def test_out_of_range(self):
        assert lookup(59, "diatonic") is None
        assert lookup(97, "diatonic") is None


class TestTremolo:
    def test_scale_notes_present(self):
        pos = tremolo_positions(60)
        scale = {60, 62, 64, 65, 67, 69, 71, 72, 74, 76, 77, 79, 81, 83,
                 84, 86, 88, 89, 91, 93, 95, 96}
        assert set(pos) == scale

    def test_semitones_absent(self):
        pos = tremolo_positions(60)
        for m in (61, 63, 73, 94):
            assert m not in pos

    def test_tabs(self):
        pos = tremolo_positions(60)
        assert pos[60] == "1B"
        assert pos[62] == "1D"
        assert pos[71] == "4D"
        assert pos[95] == "12D"

    def test_keyed_harp(self):
        pos = tremolo_positions(62)
        assert pos[62] == "1B"
        assert pos[64] == "1D"
        assert 60 not in pos
