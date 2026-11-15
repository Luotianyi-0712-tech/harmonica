"""P2a: local purchased MIDI ingest — OKPLAY titles, film catalog, registry."""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts" / "library"))

import ingest_local_midi as ilm  # noqa: E402

from backend.library import db as libdb  # noqa: E402
from backend.library.models import PROVIDERS, providers  # noqa: E402

pytestmark = pytest.mark.unit


def _one_note_midi() -> bytes:
    """Smallest type-0 MIDI the engine parser accepts (one C4 quarter note)."""
    header = (b"MThd" + (6).to_bytes(4, "big") + (0).to_bytes(2, "big")
              + (1).to_bytes(2, "big") + (96).to_bytes(2, "big"))
    events = b"\x00\x90\x3c\x40" + b"\x60\x80\x3c\x40" + b"\x00\xff\x2f\x00"
    return header + b"MTrk" + len(events).to_bytes(4, "big") + events


OKPLAY = ("OKPLAY Version 2.0\r\nLangualer=China\r\nPicture=\r\nView=\r\n\r\n"
          "稻香\r\n周杰伦/周杰伦/周杰伦\r\n\r\n对这个世界如果你有太多的抱怨\r\n")


class TestTextParsing:
    def test_okplay_gbk(self):
        title, composer = ilm.parse_okplay(ilm.decode_text(OKPLAY.encode("gbk")))
        assert (title, composer) == ("稻香", "周杰伦")

    def test_okplay_utf8_bom(self):
        raw = ("\ufeff" + OKPLAY.replace("稻香", "青花瓷")
               .replace("周杰伦", "周杰伦")).encode("utf-8")
        assert ilm.parse_okplay(ilm.decode_text(raw)) == ("青花瓷", "周杰伦")

    def test_clean_title(self):
        assert ilm.clean_title("Beyond_不再犹豫") == "Beyond 不再犹豫"
        assert ilm.clean_title("   ") == "未命名"


class TestPathMetadata:
    def test_artist_folder(self):
        parts = ["MIDI音頻", "港台歌曲", "周杰伦", "稻香.mid"]
        assert ilm.composer_from_path(parts) == "周杰伦"
        assert ilm.package_genre(parts) == "港台流行"

    def test_category_folder_is_not_artist(self):
        parts = ["MIDI音頻", "国内流行", "综合", "x.mid"]
        assert ilm.composer_from_path(parts) is None

    def test_package_genre(self):
        assert ilm.package_genre(["10178首游戏音乐", "x.mid"]) == "游戏"
        assert ilm.package_genre(["8034首手机铃声", "x.mid"]) == "铃声"
        assert ilm.package_genre(["3400首古典钢琴&管弦乐MIDI文件", "a", "x.mid"]) == "古典"

    def test_film_catalog(self, tmp_path):
        pkg = tmp_path / "113首电影音乐"
        pkg.mkdir()
        (pkg / "目录.txt").write_bytes(
            "001 碟中碟1★★★★★\r\n002 魂断蓝桥\r\n".encode("gbk"))
        out = ilm.parse_film_catalog(tmp_path)
        assert out == {"001": "碟中碟1", "002": "魂断蓝桥"}


class TestProviderRegistry:
    def test_local_midi_registered(self):
        assert "local-midi" in PROVIDERS
        entry = [p for p in providers(counts={"local-midi": 3}) if p["id"] == "local-midi"]
        assert entry, "providers() must expose local-midi"
        p = entry[0]
        assert p["tier"] == "A" and p["convertible"] is True
        assert p["license"] == "本地购买·仅自用"
        assert p["pieces"] == 3


class TestIngest:
    def test_dry_run_does_not_create_db(self, tmp_path):
        root = tmp_path / "extracted"
        pkg = root / "250首带歌词的流行歌曲"
        pkg.mkdir(parents=True)
        (pkg / "0001.MID").write_bytes(_one_note_midi())
        (pkg / "0001.TXT").write_bytes(OKPLAY.encode("gbk"))
        db = tmp_path / "library.db"
        rc = ilm.main(["--root", str(root), "--db", str(db),
                       "--dry-run", "--jobs", "1", "--json"])
        assert rc == 0
        assert not db.exists()

    def test_ingest_idempotent(self, tmp_path, capsys):
        root = tmp_path / "extracted"
        pkg = root / "250首带歌词的流行歌曲"
        pkg.mkdir(parents=True)
        (pkg / "0001.MID").write_bytes(_one_note_midi())
        (pkg / "0001.TXT").write_bytes(OKPLAY.encode("gbk"))
        db = tmp_path / "library.db"
        args = ["--root", str(root), "--db", str(db), "--jobs", "1",
                "--batch", "10", "--json"]
        assert ilm.main(args) == 0
        con = sqlite3.connect(db)
        try:
            row = con.execute(
                "SELECT id, provider, tier, title, composer, genre, license, has_midi "
                "FROM pieces").fetchone()
            assert row[0].startswith("local-midi:") and len(row[0].split(":")[1]) == 16
            assert row[1:5] == ("local-midi", "A", "稻香", "周杰伦")
            assert row[6] == "本地购买·仅自用" and row[7] == 1
            n = con.execute("SELECT COUNT(*) FROM files WHERE format='midi'").fetchone()[0]
            assert n == 1
            # re-run: same id, still one row (idempotent upsert)
            assert ilm.main(args) == 0
            assert con.execute("SELECT COUNT(*) FROM pieces").fetchone()[0] == 1
            assert con.execute("SELECT COUNT(*) FROM files").fetchone()[0] == 1
        finally:
            con.close()


class TestFileEndpoint:
    def test_chinese_license_header_does_not_500(self, tmp_path, monkeypatch):
        """``X-Library-License: 本地购买·仅自用`` must be latin-1 safe (percent-encoded)."""
        from fastapi import FastAPI
        from fastapi.testclient import TestClient

        from backend.errors import install_error_handlers
        from backend.library.ingest import attach_file, insert_piece
        from backend.routers.library import router

        pid = "local-midi:0123456789abcdef"
        db = tmp_path / "library.db"
        con = libdb.connect(db)
        libdb.init_db(con)
        insert_piece(con, {
            "id": pid, "provider": "local-midi", "tier": "A", "title": "稻香",
            "composer": "周杰伦", "genre": "中文流行", "license": "本地购买·仅自用",
            "has_midi": 0, "has_mxl": 0, "popularity": 0.0,
        })
        attach_file(con, pid, _one_note_midi())
        con.commit()
        con.close()
        monkeypatch.setenv("LIBRARY_DB", str(db))

        app = FastAPI()
        install_error_handlers(app)
        app.include_router(router)
        resp = TestClient(app).get(f"/api/library/pieces/{pid}/file")
        assert resp.status_code == 200
        assert len(resp.content) == len(_one_note_midi())
        assert resp.headers["x-library-license"].startswith("%E6%9C%AC")
