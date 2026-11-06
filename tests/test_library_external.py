"""M6d: B-tier external catalogue — links only, search cards, IMSLP seeding."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.library import db as libdb  # noqa: E402
from backend.library.external import (SEARCH_CARDS, get_external, imslp_item,
                                       search_cards, search_external, upsert_external)  # noqa: E402
from backend.library.models import PROVIDERS  # noqa: E402

pytestmark = pytest.mark.unit


class TestSearchCards:
    def test_three_origins(self):
        cards = search_cards("moonlight sonata")
        assert [c["provider"] for c in cards] == ["musescore", "ccguitar", "bilibili"]
        assert all(c["tier"] == "B" and c["convertible"] is False for c in cards)
        assert cards[0]["url"] == "https://musescore.com/sheetmusic?text=moonlight%20sonata"

    def test_encoding_cjk(self):
        url = search_cards("月光")[1]["url"]
        assert "%E6%9C%88%E5%85%89" in url

    def test_templates_match_registry(self):
        for provider, label, tmpl, note in SEARCH_CARDS:
            assert provider in PROVIDERS
            assert "{q}" in tmpl

    def test_empty_query(self):
        assert all(c["url"] for c in search_cards(""))


class TestImslpItem:
    def test_composer_split(self):
        item = imslp_item("Invention in C major, BWV 772 (Bach, Johann Sebastian)")
        assert item["composer"] == "Bach, Johann Sebastian"
        assert item["title"] == "Invention in C major, BWV 772"
        assert item["page_url"] == (
            "https://imslp.org/wiki/Invention_in_C_major,_BWV_772")
        assert item["source"] == "imslp" and item["tier"] == "B"
        assert item["file_url"] is None

    def test_no_composer(self):
        item = imslp_item("Anonymous Mass")
        assert item["composer"] is None
        assert item["page_url"].endswith("Anonymous_Mass")

    def test_skips_namespaces(self):
        assert imslp_item("Category:Bach, Johann Sebastian") is None
        assert imslp_item("") is None


class TestStorage:
    def test_upsert_and_search(self, tmp_path):
        con = libdb.connect(tmp_path / "lib.db")
        libdb.init_db(con)
        items = [imslp_item("Goldberg Variations (Bach, Johann Sebastian)"),
                 imslp_item("Moonlight Sonata (Beethoven, Ludwig van)")]
        assert upsert_external(con, items) == 2
        assert upsert_external(con, items) == 2  # idempotent
        assert con.execute("SELECT COUNT(*) FROM external_links").fetchone()[0] == 2
        hits = search_external(con, "goldberg")
        assert len(hits) == 1 and hits[0]["convertible"] is False
        assert get_external(con, hits[0]["id"])["page_url"].startswith("https://imslp.org/")
        assert search_external(con, "", provider="nope") == []
        con.close()

    def test_requires_url(self, tmp_path):
        con = libdb.connect(tmp_path / "lib.db")
        libdb.init_db(con)
        n = upsert_external(con, [{"id": "x", "title": "no url", "source": "imslp"}])
        assert n == 0
        con.close()
