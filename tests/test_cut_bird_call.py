from pathlib import Path
import wave
import hashlib
import json

import numpy as np
import pytest

from tools.cut_bird_call import (
    Clip,
    active_regions,
    cut_segments,
    parse_segments,
    validate_segments,
)


def test_parse_segments_assigns_contour_names():
    segments = parse_segments("0.05:0.17,0.17:0.35,0.43:1.0")
    assert [segment.name for segment in segments] == ["rise", "flat", "fall"]
    assert [segment.duration for segment in segments] == pytest.approx([0.12, 0.18, 0.57])


def test_parse_segments_rejects_overlap():
    with pytest.raises(ValueError, match="overlap"):
        validate_segments(parse_segments("0:0.2,0.1:0.3,0.3:0.5"), 1.0)


def test_cut_rejects_non_positive_analysis_window(tmp_path: Path):
    source = tmp_path / "source.wav"
    with wave.open(str(source), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(44100)
        output.writeframes(b"\x00\x00" * 100)
    with pytest.raises(ValueError, match="finite positive"):
        cut_segments(source, tmp_path / "out", parse_segments("0:0.02,0.02:0.04,0.04:0.06"), -1)


def test_active_regions_finds_signal_with_padding():
    samples = np.zeros(1000, dtype=np.float32)
    samples[300:700] = 0.4
    regions = active_regions(Clip(samples, 1000), frame_ms=100, padding_ms=50)
    assert len(regions) == 1
    assert regions[0] == pytest.approx((0.25, 0.75))


def test_cut_segments_writes_mono_wavs_and_manifest(tmp_path: Path):
    source = tmp_path / "source.wav"
    with wave.open(str(source), "wb") as output:
        output.setnchannels(2)
        output.setsampwidth(2)
        output.setframerate(44100)
        values = np.column_stack([
            np.arange(44100, dtype=np.int16),
            np.arange(44100, dtype=np.int16) // 2,
        ])
        output.writeframes(values.astype("<i2").tobytes())

    manifest = cut_segments(source, tmp_path / "out", parse_segments("0:0.2,0.2:0.5,0.5:0.8"), 1.0)
    assert [item["channels"] for item in manifest["samples"]] == [1, 1, 1]
    with wave.open(str(tmp_path / "out" / "pigeon_rise.wav"), "rb") as output:
        assert output.getnchannels() == 1
        assert output.getnframes() == 8820
        samples = np.frombuffer(output.readframes(8820), dtype="<i2")
        assert samples[4410] == pytest.approx(3307, abs=1)
    assert manifest["samples"][0]["start_frame"] == 0
    assert manifest["samples"][0]["end_frame"] == 8820
    assert len(manifest["source_sha256"]) == 64
    assert len(manifest["samples"][0]["sha256"]) == 64


def test_checked_in_pigeon_assets_match_manifest():
    root = Path(__file__).resolve().parent.parent
    manifest = json.loads((root / "audio/pigeon/manifest.json").read_text(encoding="utf-8"))
    for item in manifest["samples"]:
        path = root / "audio/pigeon" / item["filename"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == item["sha256"]
        with wave.open(str(path), "rb") as output:
            assert output.getframerate() == item["sample_rate"]
            assert output.getnchannels() == item["channels"]
            assert output.getsampwidth() == item["sample_width_bytes"]
            assert output.getnframes() == item["end_frame"] - item["start_frame"]
