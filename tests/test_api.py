"""Seam: HTTP API (ticket 12/16)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from fastapi.testclient import TestClient  # noqa: E402

from backend.main import app  # noqa: E402
from helpers import musicxml, TWINKLE_C  # noqa: E402

client = TestClient(app)

TWINKLE = musicxml([TWINKLE_C])


class TestConvert:
    def test_chromatic_file(self):
        r = client.post("/api/convert", files={"file": ("t.musicxml", TWINKLE)})
        assert r.status_code == 200
        body = r.json()
        assert body["note_names"][0] == "C4"
        assert body["tabs"][0] == "1B"
        assert body["backend"] == "chromatic"
        assert body["key_label"].startswith("C")
        assert body["tonic_pc"] == 0
        assert body["number_tokens"][0] == "(1)"

    def test_number_tokens_follow_transpose(self):
        r = client.post("/api/convert", files={"file": ("t.musicxml", TWINKLE)},
                        data={"transpose_semitones": "2"})
        body = r.json()
        assert body["tonic_pc"] == 2
        assert body["number_tokens"][0] == "(1)"

    def test_diatonic_file_with_bends(self):
        r = client.post("/api/convert", files={"file": ("t.musicxml", TWINKLE)},
                        data={"backend": "diatonic"})
        assert r.status_code == 200
        body = r.json()
        assert "3d-2" in body["tabs"]
        assert len(body["bends"]) > 0
        assert body["bends"][0]["technique"] in ("L1", "L2")

    def test_transpose(self):
        r = client.post("/api/convert", files={"file": ("t.musicxml", TWINKLE)},
                        data={"transpose_semitones": "2"})
        assert r.status_code == 200
        assert r.json()["note_names"][0] == "D4"
        assert r.json()["key_label"] == "D（2#）"

    def test_text_input(self):
        r = client.post("/api/convert", data={"text": TWINKLE.decode(), "fmt": "musicxml"})
        assert r.status_code == 200
        assert r.json()["note_names"][0] == "C4"

    def test_missing_input_returns_error_shape(self):
        r = client.post("/api/convert")
        assert r.status_code == 400
        body = r.json()
        assert body["code"] == "ERR_FORMAT"
        assert body["message"]

    def test_validation_error_uniform_shape(self):
        r = client.post("/api/convert-tab", json={"text": 123})
        assert r.status_code == 400
        body = r.json()
        assert body["code"] == "ERR_VALIDATION"
        assert body["message"]

    def test_bad_backend_rejected(self):
        r = client.post("/api/convert", files={"file": ("t.musicxml", TWINKLE)},
                        data={"backend": "accordion"})
        assert r.status_code == 400

    def test_garbage_file_returns_engine_error(self):
        r = client.post("/api/convert", files={"file": ("t.musicxml", b"<oops>")})
        assert r.status_code == 400
        assert r.json()["code"] == "ERR_FORMAT"


class TestParseTab:
    def test_ten_hole_tab(self):
        r = client.post("/api/parse-tab", json={"text": "1b 3d-2 4b"})
        assert r.status_code == 200
        body = r.json()
        assert body["count"] == 3
        assert [n["midi"] for n in body["notes"]] == [60, 69, 72]

    def test_bad_token_error(self):
        r = client.post("/api/parse-tab", json={"text": "1b 9x"})
        assert r.status_code == 400
        assert "9x" in r.json()["message"]

    def test_note_names(self):
        r = client.post("/api/parse-tab", json={"text": "C4 D4", "fmt": "note-names"})
        assert r.status_code == 200
        assert [n["midi"] for n in r.json()["notes"]] == [60, 62]


class TestConvertTab:
    def test_ten_hole_to_chromatic(self):
        r = client.post("/api/convert-tab", json={
            "text": "1b 3d-2 4b",
            "options": {"backend": "chromatic"},
        })
        assert r.status_code == 200
        body = r.json()
        assert body["note_names"] == ["C4", "A4", "C5"]
        assert body["tabs"] == ["1B", "3D", "4B"]

    def test_transpose_semantics_pitch_shift(self):
        r = client.post("/api/convert-tab", json={
            "text": "1b 2b",
            "options": {"backend": "chromatic", "transpose_semitones": 2},
        })
        body = r.json()
        assert body["note_names"] == ["D4", "F#4"]
        assert body["key_label"] == "D（2#）"

    def test_key_adaptation_keeps_pitch(self):
        r = client.post("/api/convert-tab", json={
            "text": "1b 2b",
            "options": {"backend": "diatonic", "apply_key_adaptation": "D"},
        })
        body = r.json()
        # C4 不在 D 琴音集 → 上移八度 C5；E4 在 D 琴上照吹
        assert body["note_names"] == ["C5", "E4"]
        assert any(d["action"] == "octave_shift" for d in body["decompositions"])

    def test_bad_token_rejected(self):
        r = client.post("/api/convert-tab", json={"text": "1b 9x"})
        assert r.status_code == 400
        assert "9x" in r.json()["message"]

    def test_midi_tab_download(self):
        r = client.post("/api/midi-tab", json={"text": "1b 2b 3b"})
        assert r.status_code == 200
        assert r.content[:4] == b"MThd"


class TestMidi:
    def test_midi_download(self):
        r = client.post("/api/midi", files={"file": ("t.musicxml", TWINKLE)})
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("audio/midi")
        assert r.content[:4] == b"MThd"


class TestSamples:
    def test_sample_list(self):
        r = client.get("/api/samples")
        assert r.status_code == 200
        assert len(r.json()["samples"]) >= 4

    def test_sample_file_served(self):
        r = client.get("/api/samples")
        name = r.json()["samples"][0]["filename"]
        f = client.get(f"/examples/{name}")
        assert f.status_code == 200
        assert len(f.content) > 0
