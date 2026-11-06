"""M6e: ``/api/library/*`` HTTP contract — A converts, B is a link (403)."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.errors import install_error_handlers  # noqa: E402
from backend.library import db as libdb  # noqa: E402
from backend.library.external import upsert_external  # noqa: E402
from backend.library.ingest import attach_file, insert_piece  # noqa: E402
from backend.routers.library import router  # noqa: E402
from engine.export import export_midi  # noqa: E402
from engine.model import Note  # noqa: E402

pytestmark = pytest.mark.unit

app = FastAPI()
install_error_handlers(app)
app.include_router(router)
client = TestClient(app)


def _midi() -> bytes:
    notes = [Note(midi=60 + i, start=float(i), duration=1.0, measure=1 + i // 4)
             for i in range(8)]
    return export_midi(notes, fifths=0, meter=(4, 4), tempo=100)


def _piece(piece_id: str, *, provider="pdmx", tier="A", title="Minuet in G",
           has_midi=True, source_url=None) -> dict:
    return {
        "id": piece_id, "provider": provider, "tier": tier, "title": title,
        "title_pinyin": None, "composer": "Bach", "genre": "classical", "key": "C",
        "meter": "4/4", "duration": 60.0, "difficulty": "easy", "instruments": "piano",
        "license": "CC BY 4.0" if tier == "A" else "按原站",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
        "source_url": source_url, "has_midi": 1 if has_midi else 0, "has_mxl": 0,
        "popularity": 2.0, "fetched_at": "2026-11-06", "midi_sha1": None,
        "midi_size": None,
    }


@pytest.fixture()
def library_db(tmp_path, monkeypatch):
    path = tmp_path / "library.db"
    con = libdb.connect(path)
    libdb.init_db(con)
    insert_piece(con, _piece("pdmx:aaa", title="Minuet in G"))
    attach_file(con, "pdmx:aaa", _midi())
    insert_piece(con, _piece("pdmx:bbb", title="作品二 月光", provider="mutopia"))
    attach_file(con, "pdmx:bbb", _midi())
    insert_piece(con, _piece("mutopia:meta", provider="mutopia", title="No MIDI here",
                             has_midi=False))
    upsert_external(con, [{
        "id": "ext:musescore:1", "title": "Moonlight Sonata", "composer": "Beethoven",
        "source": "musescore", "page_url": "https://musescore.com/score/1",
        "file_url": None, "license_note": "登录后下载", "query_url": None, "tier": "B",
    }])
    con.commit()
    con.close()
    monkeypatch.setenv("LIBRARY_DB", str(path))
    monkeypatch.setenv("LIBRARY_MODE", "standard")
    return path


class TestProviders:
    def test_providers(self, library_db):
        r = client.get("/api/library/providers")
        assert r.status_code == 200
        body = r.json()
        assert body["schema"] == "harp-library/v1"
        by_id = {p["id"]: p for p in body["providers"]}
        assert by_id["pdmx"]["convertible"] is True
        assert by_id["musescore"]["convertible"] is False
        assert by_id["pdmx"]["pieces"] == 1


class TestSearch:
    def test_search_hit(self, library_db):
        r = client.get("/api/library/search", params={"q": "minuet"})
        assert r.status_code == 200
        body = r.json()
        assert body["total"] == 1
        item = body["results"][0]
        assert item["convertible"] is True
        assert item["download_url"] == "/api/library/pieces/pdmx:aaa/file"
        assert item["license"] == "CC BY 4.0"

    def test_empty_query_lists_bundle(self, library_db):
        body = client.get("/api/library/search").json()
        assert body["total"] == 3
        assert [r["popularity"] for r in body["results"]] == [2.0, 2.0, 2.0]

    def test_cjk(self, library_db):
        body = client.get("/api/library/search", params={"q": "月光"}).json()
        assert body["total"] == 1
        assert body["results"][0]["id"] == "pdmx:bbb"

    def test_pagination(self, library_db):
        body = client.get("/api/library/search",
                          params={"page": 2, "page_size": 2}).json()
        assert body["page"] == 2 and body["page_size"] == 2
        assert len(body["results"]) == 1

    def test_b_tier_results_have_no_download(self, library_db):
        body = client.get("/api/library/search", params={"tier": "B"}).json()
        assert body["results"] == []
        assert len(body["external_results"]) >= 1
        ext = body["external_results"][0]
        assert ext["convertible"] is False and ext["download_url"] is None
        assert ext["page_url"].startswith("https://musescore.com/")
        assert len(body["search_cards"]) == 5

    def test_bad_page_param(self, library_db):
        r = client.get("/api/library/search", params={"page": 0})
        assert r.status_code == 400
        assert r.json()["code"] == "ERR_VALIDATION"


class TestDetailAndFile:
    def test_detail(self, library_db):
        body = client.get("/api/library/pieces/pdmx:aaa").json()
        assert body["piece"]["title"] == "Minuet in G"
        assert body["files"][0]["format"] == "midi"

    def test_detail_404(self, library_db):
        r = client.get("/api/library/pieces/nope")
        assert r.status_code == 404
        assert r.json()["code"] == "ERR_LIBRARY_NOT_FOUND"

    def test_file_download(self, library_db):
        r = client.get("/api/library/pieces/pdmx:aaa/file")
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("audio/midi")
        assert r.content.startswith(b"MThd")
        assert r.headers["x-library-tier"] == "A"
        assert "attachment" in r.headers["content-disposition"]

    def test_file_b_tier_403(self, library_db):
        r = client.get("/api/library/pieces/ext:musescore:1/file")
        assert r.status_code == 403
        assert r.json()["code"] == "ERR_LIBRARY_TIER"
        assert "原站" in r.json()["message"]

    def test_file_without_midi_404(self, library_db):
        r = client.get("/api/library/pieces/mutopia:meta/file")
        assert r.status_code == 404


class TestConvert:
    def test_convert_a(self, library_db):
        r = client.post("/api/library/pieces/pdmx:aaa/convert",
                        json={"options": {"backend": "chromatic"}})
        assert r.status_code == 200
        body = r.json()
        assert body["input"]["provider"] == "pdmx"
        assert body["input"]["license"] == "CC BY 4.0"
        assert body["result_id"].startswith("sha256:")
        assert len(body["tabs"]) == 8
        assert body["tabs"][0] and body["note_names"][0] == "C4"
        assert body["piece"]["id"] == "pdmx:aaa"

    def test_convert_options_flat(self, library_db):
        r = client.post("/api/library/pieces/pdmx:aaa/convert",
                        json={"backend": "diatonic", "bend_level": "L1"})
        assert r.status_code == 200
        assert r.json()["backend"] == "diatonic"

    def test_convert_unknown_option(self, library_db):
        r = client.post("/api/library/pieces/pdmx:aaa/convert", json={"nope": 1})
        assert r.status_code == 400
        assert r.json()["code"] == "ERR_VALIDATION"

    def test_convert_b_403(self, library_db):
        r = client.post("/api/library/pieces/ext:musescore:1/convert", json={})
        assert r.status_code == 403
        assert r.json()["code"] == "ERR_LIBRARY_TIER"

    def test_convert_404(self, library_db):
        r = client.post("/api/library/pieces/nope/convert", json={})
        assert r.status_code == 404

    def test_convert_repeatable(self, library_db):
        a = client.post("/api/library/pieces/pdmx:aaa/convert", json={}).json()
        b = client.post("/api/library/pieces/pdmx:aaa/convert", json={}).json()
        assert a["result_id"] == b["result_id"]


class TestAttribution:
    def test_attribution(self, library_db):
        body = client.get("/api/library/attribution").json()
        ids = {p["id"] for p in body["providers"]}
        assert "pdmx" in ids and "musescore" in ids
        assert body["storage"]["pieces"] == 3
        assert "B 级" in body["notice"]
