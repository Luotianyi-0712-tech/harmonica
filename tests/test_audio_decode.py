"""Audio decode tests (M8a) — no model, no network, stdlib-synthesised audio."""
import numpy as np
import pytest

from engine.audio import AudioError, decode_bytes
from engine.audio.decode import _decode_soundfile, _decode_wave
from engine.audio.synth import C_MAJOR_PHRASE, melody_wav, to_wav_bytes, tone_sequence

pytestmark = pytest.mark.unit
# 音频解码的可选后端：soundfile 属 requirements-audio.txt，未装时整模块跳过。
pytest.importorskip("soundfile", reason="音频可选依赖，见 requirements-audio.txt")


def test_decode_wav_mono():
    data = melody_wav(C_MAJOR_PHRASE)
    dec = decode_bytes(data, filename="phrase.wav")
    assert dec.sample_rate == 22050
    assert dec.decoder in ("pyav", "soundfile", "wave")
    assert dec.samples.dtype == np.float32
    assert dec.samples.ndim == 1
    assert 8.0 <= dec.duration <= 60.0
    assert 0.05 < dec.rms < 0.5
    assert dec.truncated is False


def test_decode_stereo_downmix():
    y = tone_sequence(C_MAJOR_PHRASE)
    dec = decode_bytes(to_wav_bytes(y, channels=2), filename="stereo.wav")
    assert dec.channels == 2
    assert abs(dec.duration - len(y) / 22050.0) < 0.1


def test_decode_resamples_44100_to_22050():
    y = tone_sequence(C_MAJOR_PHRASE, sr=44100)
    dec = decode_bytes(to_wav_bytes(y, sr=44100), filename="hi.wav")
    assert dec.sample_rate == 22050
    assert abs(dec.duration - len(y) / 44100.0) < 0.05


def test_wave_and_soundfile_fallbacks_agree():
    data = melody_wav(C_MAJOR_PHRASE)
    y_wave, sr_wave, dur_wave, _ = _decode_wave(data, 60)
    y_sf, sr_sf, dur_sf, _ = _decode_soundfile(data, 60)
    assert sr_wave == sr_sf == 22050
    assert abs(dur_wave - dur_sf) < 0.01
    assert abs(len(y_wave) - len(y_sf)) <= 1


def test_reject_empty():
    with pytest.raises(AudioError) as ei:
        decode_bytes(b"", filename="x.wav")
    assert ei.value.code == "ERR_AUDIO_FORMAT"
    assert ei.value.status == 415


def test_reject_non_audio_bytes():
    with pytest.raises(AudioError) as ei:
        decode_bytes(b"not audio at all" * 100, filename="x.bin")
    assert ei.value.code == "ERR_AUDIO_FORMAT"


def test_reject_unknown_extension():
    with pytest.raises(AudioError) as ei:
        decode_bytes(melody_wav(C_MAJOR_PHRASE), filename="x.xyz")
    assert ei.value.code == "ERR_AUDIO_FORMAT"


def test_reject_too_large():
    blob = b"RIFF" + b"\x00" * (10 * 1024 * 1024 + 10)
    with pytest.raises(AudioError) as ei:
        decode_bytes(blob, filename="big.wav")
    assert ei.value.code == "ERR_TOO_LARGE"
    assert ei.value.status == 413


def test_reject_too_short():
    with pytest.raises(AudioError) as ei:
        decode_bytes(melody_wav([60, 62, 64], note_seconds=0.5), filename="short.wav")
    assert ei.value.code == "ERR_VALIDATION"
    assert ei.value.status == 400
    assert "太短" in ei.value.message


def test_long_audio_is_truncated_with_warning():
    y = tone_sequence(C_MAJOR_PHRASE * 6, note_seconds=0.5)  # ~72 s
    dec = decode_bytes(to_wav_bytes(y), filename="long.wav")
    assert dec.truncated is True
    assert dec.duration <= 60.0 + 1e-6
    assert any("截取" in w for w in dec.warnings)


def test_m4a_without_pyav_says_install_pyav(monkeypatch):
    import engine.audio.decode as dec_mod

    def boom(*args, **kwargs):
        raise ModuleNotFoundError("No module named 'av'")

    monkeypatch.setattr(dec_mod, "_decode_pyav", boom)
    # an ISO-BMFF header is enough to reach the decoder dispatch (no real AAC)
    data = b"\x00\x00\x00\x18ftypM4A " + b"\x00" * 4096
    with pytest.raises(AudioError) as ei:
        decode_bytes(data, filename="song.m4a")
    assert ei.value.code == "ERR_AUDIO_FORMAT"
    assert "PyAV" in ei.value.message
