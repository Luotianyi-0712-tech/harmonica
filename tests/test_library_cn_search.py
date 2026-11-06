"""Chinese/pinyin search, alias resolution and B-tier cards."""
from backend.library.aliases import query_variants, suggestions
from backend.library.db import connect, init_db
from backend.library.external import search_cards, search_external
from backend.library.search import search


def _db():
    con = connect(":memory:")
    init_db(con)
    con.execute("""INSERT INTO pieces
        (id,provider,tier,title,composer,has_midi,popularity)
        VALUES ('p1','pdmx','A','Twinkle Twinkle Little Star','Traditional',1,10)""")
    con.execute("""INSERT INTO pieces
        (id,provider,tier,title,composer,has_midi,popularity)
        VALUES ('p2','pdmx','A','Für Elise','Beethoven',1,9)""")
    con.execute("""INSERT INTO external_links
        (id,title,composer,source,page_url,file_url,license_note,query_url,tier)
        VALUES ('b1','突然的自我','伍佰','musescore',
                'https://musescore.com/sheetmusic?text=x',NULL,'原站','https://example.com','B')""")
    con.execute("""INSERT INTO external_links
        (id,title,composer,source,page_url,file_url,license_note,query_url,tier)
        VALUES ('b2','权御天下','洛天依','musescore',
                'https://musescore.com/sheetmusic?text=y',NULL,'原站','https://example.com','B')""")
    con.commit()
    return con


def test_alias_variants():
    v = query_variants("小星星")
    assert "Twinkle Twinkle Little Star" in v
    assert "Twinkle" in v
    assert "Für Elise" in query_variants("致爱丽丝")
    assert "Beethoven" in query_variants("贝多芬")
    assert "Twinkle Twinkle Little Star" in query_variants("xiaoxingxing")
    assert "Wu Bai" in query_variants("wubai")
    assert suggestions("小星星")


def test_chinese_alias_finds_english_piece():
    con = _db()
    r = search(con, "小星星", page_size=5)
    assert r["total"] == 1
    assert r["matched_query"] == "Twinkle Twinkle Little Star"
    assert r["results"][0]["title"].startswith("Twinkle")
    r = search(con, "致爱丽丝", page_size=5)
    assert r["total"] == 1 and r["matched_query"] == "Für Elise"
    r = search(con, "贝多芬", page_size=5)
    assert r["total"] == 1 and r["matched_query"] == "Beethoven"


def test_wubai_and_luotianyi_external_rows():
    con = _db()
    assert search(con, "伍佰", page_size=5)["total"] == 0
    rows = search_external(con, "伍佰", limit=10)
    assert [x["title"] for x in rows] == ["突然的自我"]
    assert rows[0]["tier"] == "B" and rows[0]["convertible"] is False
    rows = search_external(con, "wubai", limit=10)
    assert rows and rows[0]["title"] == "突然的自我"
    rows = search_external(con, "洛天依", limit=10)
    assert rows and rows[0]["title"] == "权御天下"
    rows = search_external(con, "quanyu", limit=10)  # pinyin of 权御
    assert rows
    assert search_external(con, "伍佰的歌", limit=10)
    assert search_external(con, "洛天依的歌", limit=10)
    assert search_external(con, "伍佰 突然的自我", limit=10)


def test_search_cards_include_chinese_providers():
    cards = search_cards("伍佰", limit=5)
    providers = [c["provider"] for c in cards]
    assert "musescore" in providers
    assert "ccguitar" in providers
    assert "bilibili" in providers
