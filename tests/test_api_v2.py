"""v2 API contract tests (import/render/export/interchange/health)."""
from pathlib import Path

from fastapi.testclient import TestClient

from backend.main import app

ROOT = Path(__file__).resolve().parent.parent
client = TestClient(app)


def _import_twinkle():
    data = (ROOT / "examples" / "twinkle.musicxml").read_bytes()
    r = client.post("/api/import",
                    files={"file": ("twinkle.musicxml", data, "application/xml")},
                    data={"fmt": "musicxml"})
    assert r.status_code == 200, r.text
    return r.json()


def test_health():
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["schema"] == "harp-tab/v2"
    assert "engines" in body


def test_import_musicxml_v2_shape():
    body = _import_twinkle()
    assert body["schema"] == "harp-tab/v2"
    assert body["score"]["meter"] == "4/4"
    assert len(body["melody"]) == 14
    assert len(body["events"]) == 14
    assert body["layers"]["jianpu"]["svg"]
    assert body["layers"]["tab_text"]
    assert "result_id" in body
    # v1 aliases must survive one version
    assert body["tabs"] and body["number_tokens"] and body["note_names"]


def test_events_carry_start_aligned_with_melody():
    """Playback regression: every event must expose its score start in beats.

    Before the fix `events` omitted `start`, so the frontend fell back to 0 and
    scheduled every note at the same instant (audible hum instead of melody).
    """
    body = _import_twinkle()
    events = body["events"]
    melody = body["melody"]
    assert len(events) == len(melody) == 14
    assert all("start" in ev for ev in events)
    starts = [ev["start"] for ev in events]
    assert starts == [m["start"] for m in melody]
    # twinkle.musicxml is 1 beat per note: first five notes at 0..4 beats.
    assert starts[:5] == [0.0, 1.0, 2.0, 3.0, 4.0]
    assert all(b > a for a, b in zip(starts, starts[1:]))


def test_render_target_switch():
    body = _import_twinkle()
    score = body["score"]
    r = client.post("/api/render", json={
        "score": score,
        "options": {"backend": "diatonic", "bend_level": "L2"},
    })
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["target"]["backend"] == "diatonic"
    assert len(out["events"]) == len(body["events"])
    assert out["layers"]["baseline_tab"]


def test_export_formats():
    body = _import_twinkle()
    for fmt in ("text", "svg", "png", "pdf", "midi"):
        r = client.post("/api/export", json={
            "score": body["score"], "format": fmt,
            "options": {"backend": "chromatic"},
        })
        assert r.status_code == 200, (fmt, r.text[:300])
        assert len(r.content) > 20
    png = client.post("/api/export", json={"score": body["score"],
                                           "format": "png"}).content
    assert png[:8] == b"\x89PNG\r\n\x1a\n"


def test_interchange_legacy_tab():
    r = client.post("/api/interchange", json={
        "text": "1b 2d 3d-2 4b | 5d 6b 7d 8b",
        "fmt": "auto",
        "options": {"backend": "chromatic"},
    })
    assert r.status_code == 200, r.text
    out = r.json()
    assert len(out["events"]) == 8
    assert len(out["score"]["measures"]) == 2


def test_errors_are_actionable():
    r = client.post("/api/import", files={"file": ("x.txt", b"zzz", "text/plain")},
                    data={"fmt": "midi"})
    assert r.status_code in (400, 422)
    body = r.json()
    assert body["code"]
    assert body["message"]

    r = client.post("/api/render", json={})
    assert r.status_code == 400
    assert r.json()["code"] == "ERR_VALIDATION"

    r = client.get("/api/jobs/nope")
    assert r.status_code == 404
    assert r.json()["code"] == "ERR_JOB_NOT_FOUND"
