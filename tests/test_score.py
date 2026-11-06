"""Tests for v2 score normalization (measures, rests, ids)."""
from engine.model import Note, Score, Voice
from engine.score import beats_per_measure, build_measures, normalize


def _score(meter="4/4", notes=None, pickup=0.0):
    s = Score(meter=meter, pickup_beats=pickup)
    s.voices = [Voice("melody", notes or [])]
    return s


def test_beats_per_measure():
    assert beats_per_measure("4/4") == 4
    assert beats_per_measure("3/4") == 3
    assert beats_per_measure("6/8") == 3
    assert beats_per_measure("3/8") == 1.5
    assert beats_per_measure("2/2") == 4


def test_measure_grid_4_4():
    notes = [Note(60 + i, i, 1) for i in range(8)]
    s = normalize(_score(notes=notes))
    assert [m.number for m in s.measures] == [1, 2]
    assert [m.start for m in s.measures] == [0, 4]
    assert [n.measure for n in s.voices[0].notes[:4]] == [1, 1, 1, 1]
    assert [n.measure for n in s.voices[0].notes[4:]] == [2, 2, 2, 2]


def test_measure_grid_3_4():
    notes = [Note(60, i, 1) for i in range(6)]
    s = normalize(_score("3/4", notes))
    assert len(s.measures) == 2
    assert [n.measure for n in notes[:3]] == [1, 1, 1]
    assert [n.measure for n in notes[3:]] == [2, 2, 2]


def test_measure_grid_6_8():
    notes = [Note(60, 0, 1.5), Note(62, 1.5, 1.5), Note(64, 3, 1.5)]
    s = normalize(_score("6/8", notes))
    assert len(s.measures) == 2
    assert s.measures[0].beats == 3
    assert [n.measure for n in notes] == [1, 1, 2]


def test_pickup_grid():
    measures = build_measures(7.0, "4/4", pickup_beats=1.0)
    assert measures[0].pickup and measures[0].beats == 1
    assert measures[1].start == 1 and measures[1].beats == 4


def test_rests_fill_gaps():
    notes = [Note(60, 0, 1), Note(64, 3, 1)]
    s = normalize(_score(notes=notes))
    rests = s.rests
    assert len(rests) == 1
    assert rests[0].start == 1 and rests[0].duration == 2
    assert rests[0].is_rest


def test_stable_ids_unique():
    notes = [Note(60, 0, 1), Note(64, 0, 1), Note(67, 1, 1)]
    s = normalize(_score(notes=notes))
    ids = [n.id for n in s.voices[0].notes]
    assert len(ids) == len(set(ids)) == 3
    assert all(ids)


def test_quantize_grid():
    notes = [Note(60, 0.11, 0.49), Note(62, 0.52, 0.51)]
    s = normalize(_score(notes=notes), quantize=0.25)
    assert [n.start for n in notes] == [0.0, 0.5]
    assert [n.duration for n in notes] == [0.5, 0.5]
