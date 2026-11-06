"""M6a: library schema, FTS5 search, pagination, storage guard."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts" / "library"))

from backend.library import db as libdb  # noqa: E402
from backend.library.ingest import attach_file, insert_piece, normalize_license  # noqa: E402
from backend.library.models import PROVIDERS  # noqa: E402
from backend.library.search import (clamp_page, get_files, get_midi, get_piece,  # noqa: E402
                                    popular, search)
from backend.library.external import search_cards, search_external, upsert_external  # noqa: E402

pytestmark = pytest.mark.unit

GENRES = ["classical", "folk", "hymn", "pop", "game"]
COMPOSERS = ["Bach", "Beethoven", "Mozart", "Chopin", "Traditional"]
KEYS = ["C", "G", "D", "F", "Am"]


def _piece(i: int, *, provider: str = "pdmx", tier: str = "A", midi: bool = True) -> dict:
    return {
        "id": f"{provider}:{i:04d}", "provider": provider, "tier": tier,
        "title": f"Piece {i:03d} Minuet" if i % 7 == 0 else f"Piece {i:03d}",
        "title_pinyin": None, "composer": COMPOSERS[i % len(COMPOSERS)],
        "genre": GENRES[i % len(GENRES)], "key": KEYS[i % len(KEYS)],
        "meter": "4/4", "duration": 60.0 + i, "difficulty": "easy" if i % 2 else "hard",
        "instruments": "piano", "license": "CC BY 4.0",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
        "source_url": f"https://example.org/{i}", "has_midi": 1 if midi else 0,
        "has_mxl": 0, "popularity": float(i % 10), "fetched_at": "2026-11-06",
        "midi_sha1": None, "midi_size": None,
    }


@pytest.fixture()
def con(tmp_path):
    path = tmp_path / "library.db"
    c = libdb.connect(path)
    libdb.init_db(c)
    for i in range(100):
        insert_piece(c, _piece(i))
    # one real blob so file/midi helpers are covered
    insert_piece(c, _piece(999))
    attach_file(c, "pdmx:0999", b"MThd" + b"\x00" * 64)
    upsert_external(c, [{
        "id": "ext:imslp:test", "title": "Goldberg Variations", "composer": "Bach",
        "source": "imslp", "page_url": "https://imslp.org/wiki/Goldberg_Variations",
        "file_url": None, "license_note": "PD", "query_url": None, "tier": "B",
    }])
    c.commit()
    yield c, path
    c.close()


class TestSchema:
    def test_tables(self, con):
        c, _ = con
        names = {r["name"] for r in c.execute(
            "SELECT name FROM sqlite_master WHERE type IN ('table','view')")}
        for t in ("pieces", "files", "pieces_fts", "external_links", "library_meta"):
            assert t in names

    def test_meta_schema(self, con):
        c, _ = con
        assert libdb.get_meta(c, "schema") == "harp-library/v1"

    def test_storage_stats(self, con):
        c, path = con
        stats = libdb.storage_stats(c, path)
        assert stats["pieces"] == 101
        assert stats["files"] == 1
        assert stats["external_links"] == 1
        assert stats["db_bytes"] > 0
        assert stats["max_bytes"] > 0
        assert stats["by_provider"]["pdmx"] == 101


class TestSearch:
    def test_fts_hit(self, con):
        c, _ = con
        body = search(c, "Minuet")
        assert body["schema"] == "harp-library/v1"
        assert body["total"] == 15  # every 7th title contains Minuet
        assert all("minuet" in r["title"].lower() for r in body["results"])

    def test_prefix(self, con):
        c, _ = con
        assert search(c, "minu")["total"] >= 1
        assert search(c, "bach")["total"] == 20

    def test_cjk_like_fallback(self, tmp_path):
        path = tmp_path / "cjk.db"
        c = libdb.connect(path)
        libdb.init_db(c)
        insert_piece(c, {**_piece(1), "id": "mutopia:1", "title": "月光奏鸣曲",
                         "composer": "贝多芬"})
        c.commit()
        assert search(c, "月光")["total"] == 1
        assert search(c, "贝多芬")["total"] == 1
        assert search(c, "月光奏鸣曲")["total"] == 1
        c.close()

    def test_empty_query_popular(self, con):
        c, _ = con
        body = search(c, "")
        assert body["total"] == 101
        pop = [r["popularity"] for r in body["results"]]
        assert pop == sorted(pop, reverse=True)

    def test_filters(self, con):
        c, _ = con
        assert search(c, "", genre="hymn")["total"] == 20
        assert search(c, "", key="G")["total"] == 20
        assert search(c, "Minuet", provider="pdmx")["total"] == 15
        assert search(c, "", provider="mutopia")["total"] == 0

    def test_pagination(self, con):
        c, _ = con
        p1 = search(c, "", page=1, page_size=10)
        p2 = search(c, "", page=2, page_size=10)
        assert len(p1["results"]) == 10 and len(p2["results"]) == 10
        assert {r["id"] for r in p1["results"]}.isdisjoint({r["id"] for r in p2["results"]})
        assert p1["total"] == p2["total"] == 101
        assert clamp_page(0, 1000) == (1, 100)
        deep = search(c, "Minuet", page=9, page_size=20)
        assert deep["results"] == [] and deep["total"] == 15

    def test_under_200ms(self, con):
        c, _ = con
        t0 = time.perf_counter()
        search(c, "Piece", page_size=20)
        assert (time.perf_counter() - t0) * 1000 < 200

    def test_bad_fts_syntax_is_safe(self, con):
        c, _ = con
        for q in ['"', "AND", "title:", "a OR b", "*", "()"]:
            assert isinstance(search(c, q)["total"], int)


class TestPieceHelpers:
    def test_detail_and_file(self, con):
        c, _ = con
        p = get_piece(c, "pdmx:0999")
        assert p["convertible"] is True
        assert p["download_url"].startswith("/api/library/pieces/")
        assert get_files(c, "pdmx:0999")[0]["size"] == 68
        data, row = get_midi(c, "pdmx:0999")
        assert data.startswith(b"MThd") and row["id"] == "pdmx:0999"
        assert get_piece(c, "nope") is None
        assert get_midi(c, "nope") == (None, None)

    def test_metadata_only_not_convertible(self, con):
        c, _ = con
        insert_piece(c, _piece(888, midi=False))
        p = get_piece(c, "pdmx:0888")
        assert p["convertible"] is False and p["download_url"] is None
        assert get_midi(c, "pdmx:0888")[0] is None

    def test_popular(self, con):
        c, _ = con
        rows = popular(c, 5)
        assert len(rows) == 5
        assert [r["popularity"] for r in rows] == sorted(
            [r["popularity"] for r in rows], reverse=True)

    def test_external_dict(self, con):
        c, _ = con
        rows = search_external(c, "goldberg")
        assert len(rows) == 1
        assert rows[0]["tier"] == "B" and rows[0]["convertible"] is False
        assert rows[0]["page_url"].startswith("https://imslp.org/")
        assert rows[0]["download_url"] is None


class TestStorageGuard:
    def test_parse_size(self):
        assert libdb.parse_size("20GB") == 20 * 1024 ** 3
        assert libdb.parse_size("2048MB") == 2 * 1024 ** 3
        assert libdb.parse_size("1024") == 1024
        assert libdb.parse_size(None) == libdb.DEFAULT_MAX_BYTES

    def test_capacity_raises(self, con):
        c, path = con
        with pytest.raises(libdb.StorageLimitError):
            libdb.ensure_capacity(c, path, 10 ** 15, limit=1024 ** 3)
        libdb.ensure_capacity(c, path, 0, limit=1024 ** 3)  # current size is small

    def test_mode_env(self, monkeypatch):
        monkeypatch.setenv("LIBRARY_MODE", "lite")
        assert libdb.library_mode() == "lite"
        monkeypatch.setenv("LIBRARY_MODE", "bogus")
        assert libdb.library_mode() == "standard"

    def test_max_bytes_env(self, monkeypatch):
        monkeypatch.setenv("LIBRARY_MAX_BYTES", "512MB")
        assert libdb.max_bytes() == 512 * 1024 ** 2

    def test_lite_mode_caps_ingest(self, monkeypatch):
        import common
        monkeypatch.setenv("LIBRARY_MODE", "lite")
        assert common.effective_limit(None) == libdb.LITE_MAX_PIECES
        assert common.effective_limit(10) == 10
        assert common.effective_limit(9000) == libdb.LITE_MAX_PIECES
        monkeypatch.setenv("LIBRARY_MODE", "standard")
        assert common.effective_limit(None) is None


class TestProviders:
    def test_registry(self):
        from backend.library.models import providers
        rows = providers()
        by_id = {r["id"]: r for r in rows}
        assert by_id["pdmx"]["tier"] == "A" and by_id["pdmx"]["convertible"] is True
        assert by_id["musescore"]["tier"] == "B" and by_id["musescore"]["convertible"] is False
        assert by_id["musescore"]["search_url"].endswith("{q}")
        assert set(by_id) >= {"pdmx", "mutopia", "open_hymnal", "musescore", "imslp", "bitmidi"}

    def test_search_cards(self):
        cards = search_cards("巴赫")
        assert len(cards) == 3
        assert all(c["tier"] == "B" and not c["convertible"] for c in cards)
        assert all("%E5" in c["url"] or "text=" in c["url"] for c in cards)
        assert {c["provider"] for c in cards} == {"musescore", "ccguitar", "bilibili"}

    def test_normalize_license(self):
        assert normalize_license("publicdomain") == "Public Domain"
        assert normalize_license("cccasa") == "cccasa"  # unknown passes through
        assert normalize_license("ccasa") == "CC BY-SA"
        assert normalize_license(None, "CC BY 4.0") == "CC BY 4.0"

    def test_metadata_json_roundtrip(self, con):
        c, _ = con
        stats = libdb.storage_stats(c, None)
        assert json.loads(json.dumps(stats))["pieces"] == 101
