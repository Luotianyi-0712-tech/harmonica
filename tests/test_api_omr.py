"""Seam: OMR HTTP API (upload -> MusicXML -> jianpu, degradation contract)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import backend.main as backend_main  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from engine.omr.base import OMRResult  # noqa: E402
from engine.omr.registry import RecognitionReport  # noqa: E402
from helpers import TWINKLE_C, musicxml  # noqa: E402

client = TestClient(backend_main.app)

TWINKLE = musicxml([TWINKLE_C])
PNG = b"\x89PNG\r\n\x1a\nfakeimagedata"


class _FakeResult(OMRResult):
    pass


def _report(xml: bytes) -> RecognitionReport:
    return RecognitionReport(
        result=OMRResult(musicxml=xml, engine="homr", engine_version="test"),
        attempted=["homr"], errors=[])


def test_engines_endpoint():
    r = client.get("/api/omr/engines")
    assert r.status_code == 200
    assert "engines" in r.json()


def test_omr_success(monkeypatch):
    monkeypatch.setattr(backend_main, "omr_recognize",
                        lambda *a, **k: _report(TWINKLE))
    r = client.post("/api/omr", files={"file": ("s.png", PNG)})
    assert r.status_code == 200
    body = r.json()
    assert body["engine"] == "homr"
    assert "<score-partwise" in body["musicxml"]
    assert body["jianpu"] is not None
    assert body["jianpu"]["events"][0]["degree"] == "1"
    assert body["jianpu_svg"].lstrip().startswith("<svg")
    assert body["melody"][0]["midi"] == 60


def test_omr_degrades_to_staff_when_jianpu_fails(monkeypatch):
    # force jianpu conversion to blow up; request must still succeed and expose
    # the recognised staff notation.
    monkeypatch.setattr(backend_main, "omr_recognize",
                        lambda *a, **k: _report(TWINKLE))
    monkeypatch.setattr(backend_main, "jianpu_from_score",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    r = client.post("/api/omr", files={"file": ("s.png", PNG)})
    assert r.status_code == 200
    body = r.json()
    assert body["jianpu"] is None
    assert body["jianpu_svg"] is None
    assert "<score-partwise" in body["musicxml"]  # staff still returned
    assert any("简谱生成失败" in w for w in body["warnings"])


def test_omr_all_engines_fail(monkeypatch):
    empty = RecognitionReport(result=None, attempted=["homr", "oemer"],
                              errors=["homr: unavailable", "oemer: failed"])
    monkeypatch.setattr(backend_main, "omr_recognize", lambda *a, **k: empty)
    r = client.post("/api/omr", files={"file": ("s.png", PNG)})
    assert r.status_code == 422
    assert r.json()["code"] == "ERR_OMR"


def test_omr_midi_export():
    r = client.post("/api/omr/midi", json={"musicxml": TWINKLE.decode()})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("audio/midi")
    assert r.content[:4] == b"MThd"
