"""Audio L1 service tests (M8d) — the layer the v2 job router actually calls."""
import threading

import pytest

from backend.audio_service import available, transcribe
from backend.errors import ApiError
from engine.audio.synth import C_MAJOR_PHRASE, melody_wav, silence
from engine.model import Score

# 音频服务需要可选的转录引擎（basic-pitch / librosa），未装时整模块跳过。
pytest.importorskip("librosa", reason="音频可选依赖，见 requirements-audio.txt")

pytestmark = pytest.mark.integration


def _phrase_bytes():
    return melody_wav(C_MAJOR_PHRASE, note_seconds=0.5)


def test_service_returns_score_with_metadata():
    score = transcribe(_phrase_bytes(), filename="phrase.wav")
    assert isinstance(score, Score)
    assert len(score.voices) == 1
    assert len(score.voices[0].notes) >= 8
    assert score.tempo >= 40
    assert score.measures
    assert score.source["kind"] == "audio"
    assert "polyphonic_suspected" in score.source
    assert score.source["engine"] in ("basic-pitch", "pyin")
    assert isinstance(score.warnings, list)
    # notes are quarter-note units inside the bar grid
    total = max(n.start + n.duration for n in score.voices[0].notes)
    bar_sum = sum(m.beats for m in score.measures)
    assert total <= bar_sum + 1e-6


def test_bpm_override_wins():
    score = transcribe(_phrase_bytes(), filename="phrase.wav", bpm=100)
    assert score.tempo == 100
    assert score.source["bpm_source"] == "user"


def test_short_audio_is_rejected():
    data = melody_wav([60, 62, 64], note_seconds=0.5)
    with pytest.raises(ApiError) as ei:
        transcribe(data, filename="short.wav")
    assert ei.value.code == "ERR_VALIDATION"
    assert ei.value.status == 400


def test_only_mono_mode_is_supported():
    with pytest.raises(ApiError) as ei:
        transcribe(_phrase_bytes(), filename="x.wav", mode="poly")
    assert ei.value.code == "ERR_VALIDATION"


def test_cancelled_job_returns_none():
    event = threading.Event()
    event.set()
    assert transcribe(_phrase_bytes(), filename="x.wav", cancel_event=event) is None


@pytest.mark.slow
def test_silence_is_reported_as_no_notes():
    from engine.audio.synth import to_wav_bytes

    with pytest.raises(ApiError) as ei:
        transcribe(to_wav_bytes(silence(10.0)), filename="silence.wav")
    assert ei.value.code == "ERR_NO_NOTES"


def test_available_reports_engines():
    info = available()
    assert info["scope"] == "mono-L1"
    assert info["max_seconds"] == 60
    assert "1/16" in info["grids"]
    assert info["engines"]
