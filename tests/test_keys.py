"""Tests for Krumhansl key detection."""
from engine.keys import detect_key, jianpu_tonic_pc
from engine.model import Note


def _scale(root, intervals, dur=1.0):
    return [Note(root + i, idx * dur, dur) for idx, i in enumerate(intervals)]


def test_c_major():
    notes = _scale(60, [0, 2, 4, 5, 7, 9, 11, 12])
    guess = detect_key(notes)
    assert guess.tonic_pc == 0
    assert guess.mode == "major"
    assert guess.fifths == 0


def test_g_major():
    notes = _scale(67, [0, 2, 4, 5, 7, 9, 11, 12])
    guess = detect_key(notes)
    assert guess.tonic_pc == 7
    assert guess.mode == "major"
    assert guess.fifths == 1


def test_a_minor():
    notes = _scale(69, [0, 2, 3, 5, 7, 8, 10, 12])
    guess = detect_key(notes)
    assert guess.tonic_pc == 9
    assert guess.mode == "minor"
    assert guess.fifths == 0  # relative major C


def test_empty_uses_default():
    guess = detect_key([], default_fifths=2, default_mode="major")
    assert guess.fifths == 2
    assert guess.confidence == 0


def test_jianpu_tonic_relative_major():
    assert jianpu_tonic_pc(0, "minor") == 0   # A minor -> C
    assert jianpu_tonic_pc(1, "minor") == 7   # E minor -> G
    assert jianpu_tonic_pc(2, "major") == 2   # D major -> D
