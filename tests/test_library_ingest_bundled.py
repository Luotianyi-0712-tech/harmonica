"""M6c: bundled sources — Mutopia table parser / licence mapping, Open Hymnal zip."""
from __future__ import annotations

import io
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts" / "library"))

import ingest_mutopia  # noqa: E402
import ingest_open_hymnal  # noqa: E402

from backend.library import db as libdb  # noqa: E402
from backend.library.search import search  # noqa: E402

pytestmark = pytest.mark.unit

FIXTURES = Path(__file__).parent / "fixtures" / "library"
MIDI = b"MThd\x00\x00\x00\x06\x00\x01\x00\x02\x01\xe0" + b"\x00" * 24


class TestMutopiaParser:
    def test_parse_two_pieces(self):
        pieces = ingest_mutopia.parse_table(
            (FIXTURES / "mutopia_table.html").read_text(encoding="utf-8"))
        assert len(pieces) == 2
        first, second = pieces
        assert first["title"].startswith("Ich ruf zu dir")
        assert first["composer"] == "Anonymous"
        assert first["license"] == "Public Domain"
        assert first["license_url"].endswith("legal.html#publicdomain")
        assert first["source_url"].endswith("piece-info.cgi?id=578")
        assert first["mid_url"].endswith("Ich_ruf.mid")
        assert second["license"] == "CC BY-SA"
        assert second["composer"] == "Bach, J.S."
        assert second["mutopia_id"] == "1234"

    def test_parse_empty(self):
        assert ingest_mutopia.parse_table("") == []
        assert ingest_mutopia.parse_table("<table><tr><td>no midi</td></tr></table>") == []

    def test_license_mapping_direct(self):
        from backend.library.ingest import normalize_license
        assert normalize_license("ccasa") == "CC BY-SA"
        assert normalize_license("cca") == "CC BY"


class TestOpenHymnal:
    def _zip(self) -> bytes:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("hymns/001 Amazing Grace.mid", MIDI)
            zf.writestr("hymns/002 Holy Holy Holy.mid", MIDI + b"\x01")
            zf.writestr("hymns/003 Broken.mid", b"nope")
            zf.writestr("readme.txt", "not music")
        return buf.getvalue()

    def test_ingest(self, tmp_path):
        db = tmp_path / "lib.db"
        stats = ingest_open_hymnal.ingest_zip(self._zip(), db)
        assert stats["inserted"] == 2 and stats["skipped"] == 1
        con = libdb.connect(db)
        row = con.execute("SELECT * FROM pieces WHERE id='openhymnal:001 Amazing Grace'").fetchone()
        assert row["title"] == "Amazing Grace"
        assert row["license"] == "Public Domain"
        assert row["has_midi"] == 1
        assert search(con, "amazing")["total"] == 1
        con.close()

    def test_title_of(self):
        assert ingest_open_hymnal._title_of("hymns/42 Now Thank We All.mid") == "Now Thank We All"
        assert ingest_open_hymnal._title_of("Amazing grace.mid") == "Amazing grace"

    def test_bad_zip(self, tmp_path):
        with pytest.raises(SystemExit):
            ingest_open_hymnal.ingest_zip(b"not a zip", tmp_path / "x.db")
