"""Tests for v2 melody voice picking and chord collapse."""
from engine.melody import extract_melody, melody_rests, pick_melody_voice
from engine.model import Note, Score, Voice
from engine.score import normalize


def test_pick_monophonic_melody_over_chord_bed():
    melody = [Note(m, i, 1) for i, m in enumerate([72, 74, 76, 77])]
    chords = [Note(m, i, 1) for i in range(4) for m in (48, 52, 55)]
    s = Score()
    s.voices = [Voice("chords", chords), Voice("melody", melody)]
    assert pick_melody_voice(s) == 1


def test_pick_respects_chosen():
    s = Score()
    s.voices = [Voice("a", [Note(60, 0, 1)]), Voice("b", [Note(72, 0, 1)])]
    assert pick_melody_voice(s, 0) == 0


def test_chord_collapse_keeps_top():
    notes = [Note(60, 0, 1), Note(64, 0, 1), Note(67, 0, 1), Note(72, 1, 1)]
    s = Score()
    s.voices = [Voice("v", notes)]
    melody, decomps = extract_melody(s)
    assert [n.midi for n in melody] == [67, 72]
    assert any(d.action == "chord_collapsed" for d in decomps)


def test_rests_between_melody_notes():
    notes = [Note(60, 0, 1), Note(64, 3, 1)]
    s = normalize(Score(voices=[Voice("m", notes)]))
    melody, _ = extract_melody(s)
    rests = melody_rests(s, melody)
    assert len(rests) == 1
    assert rests[0].start == 1 and rests[0].duration == 2
