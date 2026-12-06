"""Offline tests for the 2qupu local metadata catalog."""
from __future__ import annotations

import sqlite3

from backend.library import score_catalog
from tools import index_2qupu

ROW = {
    "detail_url": "https://www.2qupu.com/tongsu/20160927/5755.html",
    "title": "出塞曲（席慕蓉词 李南华曲）",
    "category": "tongsu",
    "kind": "jianpu",
    "lyricist": "席慕蓉",
    "composer": "李南华",
    "performer": "蔡琴",
    "published": "2016-09-27",
}
ROW2 = {
    "detail_url": "https://www.2qupu.com/jita/20220826/25013.html",
    "title": "北方女王（尧十三演唱 C调指法编配）",
    "category": "jita",
    "kind": "jitapu",
    "lyricist": "",
    "composer": "尧十三",
    "performer": "尧十三",
    "published": "2022-08-26",
}

CATEGORY_HTML = """
<div class="clear pages"><a class="a1">2条</a></div>
<table class="list-t"><tbody>
<tr><td class="td1">1</td>
<td class="td2"><a href="https://www.2qupu.com/tongsu/20160927/5755.html" target="_blank">出塞曲（席慕蓉词 李南华曲）</a></td>
<td class="td3">通俗</td><td class="td4">席慕蓉</td><td class="td5">李南华</td><td class="td6">蔡琴</td><td class="td7">2016-09-27</td></tr>
<tr><td class="td1">2</td>
<td class="td2"><a href="https://www.2qupu.com/tongsu/20160927/5756.html" target="_blank">等你的故事</a></td>
<td class="td3">通俗</td><td class="td4"> -- </td><td class="td5"> -- </td><td class="td6"> -- </td><td class="td7">2016-09-27</td></tr>
</tbody></table>
"""


def test_parse_category_extracts_metadata():
    total, pages, rows = index_2qupu.parse_category(CATEGORY_HTML, "tongsu")
    assert total == 2 and pages == 1
    assert len(rows) == 2
    assert rows[0]["title"].startswith("出塞曲")
    assert rows[0]["detail_url"].endswith("/5755.html")
    assert rows[0]["composer"] == "李南华"
    assert rows[0]["kind"] == "jianpu"


def test_catalog_build_status_and_search(tmp_path, monkeypatch):
    db = tmp_path / "2qupu.sqlite"
    monkeypatch.setenv("SCORE_SITE_CATALOG_DB", str(db))
    assert score_catalog.status()["available"] is False
    assert score_catalog.search("出塞曲") == []
    count = score_catalog.build([ROW, ROW2], db_file=str(db), categories=2)
    assert count == 2
    status = score_catalog.status()
    assert status["available"] is True and status["count"] == 2
    hits = score_catalog.search("出塞曲")
    assert [h["detail_url"] for h in hits] == [ROW["detail_url"]]
    assert score_catalog.search("李南华")[0]["title"].startswith("出塞曲")
    assert [h["kind"] for h in score_catalog.search("", kind="qupu")] == []
    assert score_catalog.search("北方", kind="jitapu")[0]["detail_url"] == ROW2["detail_url"]
    assert score_catalog.search("北方", kind="jianpu") == []


def test_catalog_build_is_atomic_and_missing_db_is_safe(tmp_path):
    db = tmp_path / "catalog.sqlite"
    score_catalog.build([ROW], db_file=str(db))
    assert db.exists()
    conn = sqlite3.connect(db)
    try:
        assert conn.execute("select count(*) from entries").fetchone()[0] == 1
    finally:
        conn.close()
