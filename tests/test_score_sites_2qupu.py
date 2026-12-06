"""Offline tests for the 爱曲谱网 (2qupu.com) provider.

No network: search/detail HTML and the image response are fixtures. The live
smoke test lives in the acceptance steps, not here.
"""
from __future__ import annotations

import urllib.parse

import pytest

from backend.library import score_sites as sites

TARGET = "https://www.2qupu.com/tongsu/20160927/5755.html"
IMAGE = "https://file.2qupu.com/2016/0927/201609272329335.gif"

SEARCH_HTML = """
<ul class="list_box">
  <li>
    <h5><a href="https://www.2qupu.com/tongsu/20160927/5755.html" target="_blank">
      <font color=red>出塞曲</font>（席慕蓉词 李南华曲）</a></h5>
    <span class="att">演唱(奏)：蔡琴</span>
  </li>
  <li>
    <h5><a href="https://www.2qupu.com/jita/20220826/25013.html" target="_blank">
      北方女王（尧十三演唱 C调指法编配）</a></h5>
    <span class="att">演唱(奏)：尧十三</span>
  </li>
</ul>
<a href="https://www.2qupu.com/hot/chusequ/">出塞曲</a>
"""

DETAIL_HTML = """
<html><head><title>出塞曲（席慕蓉词 李南华曲）简谱-通俗曲谱-爱曲谱网</title></head>
<body>
<h1>出塞曲（席慕蓉词 李南华曲）</h1>
<img src="https://www.2qupu.com/statics/images/logo.gif">
<img src="https://file.2qupu.com/2016/0927/201609272329335.gif">
</body></html>
"""


def _provider():
    return sites._PROVIDERS["2qupu"]


def test_providers_expose_2qupu_contract():
    item = next(p for p in sites.providers() if p["id"] == "2qupu")
    assert item["label"] == "爱曲谱网"
    assert item["homepage"].startswith("https://www.2qupu.com")
    assert item["searchable"] is True and item["direct_image"] is True
    assert {k["id"] for k in item["kinds"]} == {"qupu", "jianpu", "jitapu"}
    assert item["image_hosts"] == ["file.2qupu.com"]
    assert "search_url" not in item and "search_params" not in item


def test_parse_search_finds_target_and_ignores_hot_links():
    items = sites.parse_2qupu_search_html(SEARCH_HTML, kind="qupu", limit=10)
    assert [i["detail_url"] for i in items] == [
        TARGET, "https://www.2qupu.com/jita/20220826/25013.html"]
    target = items[0]
    assert target["title"] == "出塞曲（席慕蓉词 李南华曲）"
    assert target["source"] == "2qupu" and target["kind"] == "jianpu"
    assert items[1]["kind"] == "jitapu"


def test_parse_search_kind_filters():
    target = sites.parse_2qupu_search_html(SEARCH_HTML, kind="jianpu", limit=10)
    guitar = sites.parse_2qupu_search_html(SEARCH_HTML, kind="jitapu", limit=10)
    assert [i["kind"] for i in target] == ["jianpu"]
    assert [i["kind"] for i in guitar] == ["jitapu"]


def test_parse_detail_uses_h1_and_allows_only_file_host():
    item = sites.parse_detail_html(DETAIL_HTML, detail_url=TARGET,
                                   provider=_provider())
    assert item["title"] == "出塞曲（席慕蓉词 李南华曲）"
    assert item["source"] == "2qupu" and item["source_label"] == "爱曲谱网"
    assert item["kind"] == "jianpu" and item["detail_url"] == TARGET
    assert item["image_urls"] == [IMAGE]
    assert item["downloadable"] is True


def test_normalize_detail_url_rejects_foreign_hosts_and_paths():
    assert sites._normalize_detail_url(TARGET, _provider()) == TARGET
    with pytest.raises(sites.ScoreSiteError) as exc:
        sites._normalize_detail_url("https://evil.example/tongsu/20160927/5755.html",
                                    _provider())
    assert exc.value.code == "ERR_SCORE_SITE_HOST"
    with pytest.raises(sites.ScoreSiteError):
        sites._normalize_detail_url("https://www.2qupu.com/tongsu/5755.html",
                                    _provider())


def test_fetch_image_sends_2qupu_referer(monkeypatch):
    seen = {}

    class Resp:
        status = 200
        url = IMAGE
        body = b"RIFF....WEBP" + b"x" * 32

        def header(self, key, default=""):
            return ("image/webp" if key.lower() == "content-type" else default)

    def fake_request(method, url, **kwargs):
        seen.update({"method": method, "url": url, **kwargs})
        return Resp()

    monkeypatch.setattr(sites, "_request", fake_request)
    value = sites.fetch_image(IMAGE, source="2qupu")
    assert value["content_type"] == "image/webp"
    assert seen["headers"]["Referer"] == "https://www.2qupu.com/"
    assert seen["headers"]["Accept"].startswith("image/")
    assert seen["allowed_hosts"] == ("file.2qupu.com",)


def test_2qupu_search_url_is_get_with_q(monkeypatch):
    seen = {}

    class Resp:
        status = 200
        body = b"<ul class='list_box'></ul>"
        headers = {"content-type": "text/html; charset=utf-8"}
        url = "https://www.2qupu.com/index.php"

        def header(self, key, default=""):
            return self.headers.get(key.lower(), default)

    def fake_request(method, url, **kwargs):
        seen.update({"method": method, "url": url, **kwargs})
        return Resp()

    monkeypatch.setattr(sites, "_request", fake_request)
    monkeypatch.setattr(sites, "_SEARCH_CACHE", sites._TTLCache())
    monkeypatch.setattr(sites.score_catalog, "search",
                        lambda q, kind="qupu", limit=24: [])
    payload = sites.search("出塞曲", source="2qupu", kind="qupu", limit=3)
    assert payload["source_label"] == "爱曲谱网"
    assert payload["items"] == []
    assert seen["method"] == "GET"
    assert "q=%E5%87%BA%E5%A1%9E%E6%9B%B2" in seen["url"]
    assert seen["headers"]["Referer"] == "https://www.2qupu.com/"


def test_search_accepts_a_pasted_2qupu_detail_url(monkeypatch):
    monkeypatch.setattr(sites, "_SEARCH_CACHE", sites._TTLCache())
    monkeypatch.setattr(sites, "detail", lambda url, source="2qupu": {
        "id": "2qupu:tongsu:5755", "title": "出塞曲（席慕蓉词 李南华曲）",
        "source": "2qupu", "source_label": "爱曲谱网", "kind": "jianpu",
        "kind_label": "简谱", "detail_url": TARGET,
        "image_urls": [IMAGE], "image_count": 1, "detail_loaded": True,
        "downloadable": True, "license_note": sites.LICENSE_NOTE,
    })
    payload = sites.search(TARGET, source="2qupu", kind="jianpu", limit=3)
    assert len(payload["items"]) == 1
    assert payload["items"][0]["title"].startswith("出塞曲")
    assert payload["items"][0]["image_urls"] == [IMAGE]


def test_catalog_hit_is_used_before_upstream(monkeypatch):
    monkeypatch.setattr(sites, "_SEARCH_CACHE", sites._TTLCache())
    monkeypatch.setattr(sites.score_catalog, "search", lambda q, kind="qupu", limit=24: [{
        "detail_url": TARGET, "title": "出塞曲（席慕蓉词 李南华曲）",
        "category": "tongsu", "kind": "jianpu", "composer": "李南华",
        "lyricist": "席慕蓉", "performer": "蔡琴", "published": "2016-09-27",
    }])
    monkeypatch.setattr(sites, "detail", lambda url, source="2qupu": {
        "title": "出塞曲（席慕蓉词 李南华曲）", "image_urls": [IMAGE],
        "image_count": 1, "detail_url": url,
    })
    payload = sites.search("出塞曲", source="2qupu", kind="qupu", limit=3)
    assert payload["catalog_hits"] is True
    assert payload["items"][0]["detail_url"] == TARGET
    assert payload["items"][0]["category_label"] == "通俗"
    assert payload["items"][0]["image_urls"] == [IMAGE]
