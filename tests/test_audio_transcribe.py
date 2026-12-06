"""Note-event post-processing and engine fallback tests (M8b)."""
import numpy as np
import pytest

from engine.audio import AudioError, NoteEvent
from engine.audio.synth import C_MAJOR_PHRASE, silence, tone_sequence
from engine.audio.transcribe import (MIN_NOTE_SECONDS, available_engines,
                                     postprocess, transcribe)

pytestmark = pytest.mark.unit
# 转录引擎（basic-pitch / librosa.pyin）是可选依赖，未装时整模块跳过。
pytest.importorskip("librosa", reason="音频可选依赖，见 requirements-audio.txt")


def _ev(start, end, midi, conf=0.8):
    return (start, end, midi, conf)


def test_short_blips_are_filtered():
    raw = [_ev(0.0, 0.02, 60), _ev(0.5, 1.0, 62)]
    out = postprocess(raw)
    assert len(out.notes) == 1
    assert out.notes[0].midi == 62


def test_rearticulation_is_glued():
    raw = [_ev(0.0, 0.46, 60), _ev(0.50, 0.90, 60)]   # 40 ms gap
    out = postprocess(raw)
    assert len(out.notes) == 1
    assert out.notes[0].duration == pytest.approx(0.90, abs=1e-6)


def test_long_gap_is_not_glued():
    raw = [_ev(0.0, 0.40, 60), _ev(0.60, 1.00, 60)]   # 200 ms gap
    out = postprocess(raw)
    assert len(out.notes) == 2


def test_same_onset_keeps_most_confident_and_flags_polyphony():
    raw = [_ev(1.0, 1.5, 64, 0.5), _ev(1.01, 1.5, 67, 0.9), _ev(0.0, 0.5, 60, 0.9)]
    out = postprocess(raw)
    assert out.polyphonic_suspected is True
    assert out.collapsed == 1
    kept = [n for n in out.notes if n.midi == 67]
    assert kept and kept[0].start == pytest.approx(1.01, abs=1e-6)  # highest confidence wins
    assert any("多声部" in w for w in out.warnings)


def test_overlap_without_shared_onset_flags_too():
    raw = [_ev(0.0, 1.0, 60, 0.9), _ev(0.2, 1.0, 64, 0.8)]
    out = postprocess(raw)
    assert out.overlap_ratio > 0.2
    assert out.polyphonic_suspected is True


def test_out_of_range_pitch_is_dropped():
    raw = [_ev(0.0, 0.5, 20), _ev(0.5, 1.0, 120), _ev(1.0, 1.5, 60)]
    out = postprocess(raw)
    assert [n.midi for n in out.notes] == [60]


def test_empty_input_yields_empty_transcription():
    out = postprocess([])
    assert out.notes == []
    assert out.polyphonic_suspected is False


def test_note_confidence_is_clamped():
    out = postprocess([_ev(0.0, 0.5, 60, 3.2)])
    assert out.notes[0].confidence == 1.0


def test_available_engines_lists_installed():
    assert "pyin" in available_engines()


@pytest.mark.slow
def test_silence_raises_no_notes():
    with pytest.raises(AudioError) as ei:
        transcribe(silence(10.0))
    assert ei.value.code == "ERR_NO_NOTES"


@pytest.mark.slow
def test_pyin_engine_finds_synth_melody():
    y = tone_sequence(C_MAJOR_PHRASE, note_seconds=0.5)
    tr = transcribe(y, engine="pyin")
    assert tr.engine == "pyin"
    assert len(tr.notes) >= 6
    pitches = [n.midi for n in tr.notes]
    # the phrase is C major around C4–C5
    assert min(pitches) >= 55 and max(pitches) <= 85


@pytest.mark.slow
def test_basic_pitch_engine_finds_synth_melody():
    if "basic-pitch" not in available_engines():
        pytest.skip("basic-pitch not installed")
    y = tone_sequence(C_MAJOR_PHRASE, note_seconds=0.5)
    tr = transcribe(y, engine="basic-pitch")
    assert tr.engine == "basic-pitch"
    assert len(tr.notes) >= 8
    assert all(MIN_NOTE_SECONDS <= n.duration for n in tr.notes)
