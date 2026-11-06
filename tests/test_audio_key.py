"""Key detection tests (M8c) — music21 KS with the engine histogram as a check."""
import pytest

from engine.audio.key import apply_to_score, detect
from engine.audio.quantize import build_score, snap_events
from engine.audio import NoteEvent

pytestmark = pytest.mark.unit


def _score_from_midis(midis, *, start_step=0.5, bpm=120):
    events = [NoteEvent(start=i * start_step, end=(i + 1) * start_step, midi=m,
                        confidence=0.9)
              for i, m in enumerate(midis)]
    notes, _ = snap_events(events, bpm=bpm, grid="1/16")
    return build_score(notes, bpm=bpm, title="key-test")


def test_c_major_scale_is_major_c():
    score = _score_from_midis([60, 62, 64, 65, 67, 69, 71, 72,
                               72, 71, 69, 67, 65, 64, 62, 60])
    guess = apply_to_score(score)
    assert guess.mode == "major"
    assert score.mode == "major"
    assert score.fifths == 0
    assert score.key_explicit is True
    assert 0.0 <= guess.confidence <= 1.0


def test_empty_notes_defaults_to_c_with_warning():
    guess = detect([])
    assert guess.mode == "major" and guess.fifths == 0
    assert guess.source == "default"
    assert guess.warnings


def test_short_clip_is_not_promoted_to_a_key():
    score = _score_from_midis([60, 64, 67])
    guess = apply_to_score(score)
    assert guess.warnings             # "片段较短"/"置信度低"
    assert score.key_explicit is False
    assert score.fifths == 0 and score.mode == "major"


def test_guess_label_is_human_readable():
    guess = detect([])
    assert guess.label in ("C major", "C minor")
