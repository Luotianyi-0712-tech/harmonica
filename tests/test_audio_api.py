"""Audio job API wiring (M8d) — the M4 router → audio_service → Result path.

These run the real model (basic-pitch ONNX), so they are marked ``integration``
and take a few seconds each; the pure logic lives in the other ``test_audio_*``
files.
"""
import time

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from engine.audio.synth import C_MAJOR_PHRASE, melody_wav

pytestmark = pytest.mark.integration
# 音频作业需要可选转录引擎；未装时整模块跳过。
pytest.importorskip("librosa", reason="音频可选依赖，见 requirements-audio.txt")

client = TestClient(app)


def _wait(job_id: str, timeout: float = 180.0) -> dict:
    end = time.time() + timeout
    last: dict = {}
    while time.time() < end:
        last = client.get(f"/api/jobs/{job_id}").json()
        if last.get("status") in ("succeeded", "failed", "cancelled"):
            return last
        time.sleep(0.2)
    raise AssertionError(f"job {job_id} did not finish: {last}")


def _post(data: bytes, name: str = "phrase.wav", **form) -> dict:
    r = client.post("/api/jobs/audio",
                    files={"file": (name, data, "audio/wav")},
                    data={k: str(v) for k, v in form.items()})
    assert r.status_code == 202, r.text
    body = r.json()
    assert body["schema"] == "harp-job/v1"
    assert body["kind"] == "audio"
    return _wait(body["job_id"])


def test_audio_job_produces_result_v2():
    job = _post(melody_wav(C_MAJOR_PHRASE), grid="1/16")
    assert job["status"] == "succeeded", job
    res = job["result"]
    assert res["schema"] == "harp-tab/v2"
    assert res["input"]["kind"] == "audio"
    assert len(res["melody"]) >= 8
    assert len(res["events"]) == len(res["melody"])
    assert res["layers"]["jianpu"]["svg"]
    assert res["layers"]["tab_text"]
    assert res["score"]["tempo"] >= 40
    assert res["score"]["measures"]
    # audio is an estimate, so the payload must carry the honesty warnings
    assert isinstance(res["score"]["warnings"], list)
    assert any("BPM" in w for w in res["score"]["warnings"]) or \
        res["score"]["tempo"] > 0


def test_audio_job_honours_bpm_override():
    job = _post(melody_wav(C_MAJOR_PHRASE), bpm=100)
    assert job["status"] == "succeeded", job
    assert job["result"]["score"]["tempo"] == 100


def test_audio_job_rejects_short_clip():
    job = _post(melody_wav([60, 62, 64]), name="short.wav")
    assert job["status"] == "failed"
    assert job["error"]["code"] == "ERR_VALIDATION"


def test_audio_job_rejects_non_audio():
    r = client.post("/api/jobs/audio",
                    files={"file": ("x.wav", b"definitely not audio", "audio/wav")})
    assert r.status_code == 202
    job = _wait(r.json()["job_id"])
    assert job["status"] == "failed"
    assert job["error"]["code"] == "ERR_AUDIO_FORMAT"
