"""Beat/quantization tests (M8c) — pure numpy, no model download."""
import numpy as np
import pytest

from engine.audio import NoteEvent
from engine.audio.quantize import (DEFAULT_BPM, build_score, estimate_beat,
                                   parse_grid, snap_events)
from engine.audio.synth import click_track

pytestmark = pytest.mark.unit
# 节拍估计依赖 librosa；未装（见 requirements-audio.txt）时整模块跳过。
pytest.importorskip("librosa", reason="音频可选依赖，见 requirements-audio.txt")


def _note(start, end, midi=60, conf=0.8):
    return NoteEvent(start=start, end=end, midi=midi, confidence=conf)


def test_parse_grid():
    assert parse_grid("1/16") == 0.25
    assert parse_grid("1/8") == 0.5
    assert parse_grid("1/4") == 1.0
    assert parse_grid("triplet") == pytest.approx(1 / 3)
    assert parse_grid(0.5) == 0.5
    assert parse_grid("nonsense") == 0.25
    assert parse_grid(None) == 0.25


def test_seconds_to_quarter_notes_at_60bpm():
    # at 60 BPM one second is exactly one quarter note
    notes, warns = snap_events([_note(0.0, 1.0), _note(1.0, 1.5)], bpm=60, grid="1/8")
    assert [n.start for n in notes] == [0.0, 1.0]
    assert notes[0].duration == pytest.approx(1.0)
    assert notes[1].duration == pytest.approx(0.5)
    assert notes[0].tuplet is None
    assert isinstance(warns, list)


def test_snaps_offgrid_onsets():
    notes, _ = snap_events([_note(0.26, 0.55), _note(1.03, 1.30)], bpm=60, grid="1/16")
    assert [round(n.start, 6) for n in notes] == [0.25, 1.0]


def test_triplet_preferred_only_when_clearly_closer():
    tri, _ = snap_events([_note(0.34, 0.67)], bpm=60, grid="1/16", allow_triplet=True)
    assert tri[0].start == pytest.approx(1 / 3, abs=1e-6)
    assert tri[0].tuplet == (3, 2)
    straight, _ = snap_events([_note(0.50, 0.75)], bpm=60, grid="1/16", allow_triplet=True)
    assert straight[0].tuplet is None


def test_triplet_can_be_disabled():
    notes, _ = snap_events([_note(0.34, 0.67)], bpm=60, grid="1/16", allow_triplet=False)
    assert notes[0].tuplet is None


def test_minimum_duration_is_one_grid_unit():
    notes, _ = snap_events([_note(0.0, 0.02)], bpm=60, grid="1/8")
    assert notes[0].duration >= 0.25


def test_same_grid_slot_keeps_most_confident():
    notes, warns = snap_events([_note(0.96, 1.2, 60, 0.3), _note(1.04, 1.3, 64, 0.9)],
                               bpm=60, grid="1/8")
    assert len(notes) == 1
    assert notes[0].midi == 64
    assert any("同一拍点" in w for w in warns)


def test_note_is_truncated_by_next_onset():
    notes, warns = snap_events([_note(0.0, 2.0, 60), _note(1.0, 1.5, 62)],
                               bpm=60, grid="1/8")
    assert notes[0].duration == pytest.approx(1.0)
    assert any("截断" in w for w in warns)


def test_build_score_produces_v2_score():
    notes, _ = snap_events([_note(0.0, 0.5, 60), _note(0.5, 1.0, 62),
                            _note(1.0, 1.5, 64), _note(1.5, 2.0, 65)],
                           bpm=120, grid="1/16")
    score = build_score(notes, bpm=120, title="Phrase",
                        source={"kind": "audio", "name": "p.wav"})
    assert score.tempo == 120
    assert score.meter == "4/4"
    assert len(score.voices) == 1
    assert len(score.voices[0].notes) == 4
    assert score.measures and score.measures[0].number == 1
    assert all(n.id for n in score.voices[0].notes)
    assert score.source["kind"] == "audio"
    # rests are explicit after normalize()
    assert isinstance(score.rests, list)


def test_build_score_bad_bpm_falls_back():
    score = build_score([], bpm=0, title="empty")
    assert score.tempo >= 1


@pytest.mark.slow
def test_estimate_beat_click_track():
    y = click_track(bpm=120, seconds=12.0)
    beat = estimate_beat(y, 22050)
    assert 108 <= beat.bpm <= 132
    assert beat.source == "librosa"
    assert len(beat.beats) >= 8
