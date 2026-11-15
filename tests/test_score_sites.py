"""Offline tests for the online score-site integration (jianpujia).

No real network is used: ``backend.library.score_sites._request`` is replaced by
an in-memory fake that serves local HTML/GIF fixtures. The tests cover result
parsing, kind filtering/dedupe, detail image extraction, the image proxy's host
allow-list/content-type/size guards, friendly error mapping and the TTL cache.
"""
from __future__ import annotations

import sys
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.errors import install_error_handlers          # noqa: E402
from backend.library import score_sites as sites            # noqa: E402
from backend.routers.score_sites import router              # noqa: E402

# Capture the real transport before the autouse fixture monkeypatches it.
REAL_REQUEST = sites._request

SEARCH_URL = "https://www.jianpujia.com/e/search/index.php"
RESULT_URL = "https://www.jianpujia.com/e/search/result/?searchid=2201"
DETAIL_436573 = "https://www.jianpujia.com/jianpu/436573.html"
DETAIL_442643 = "https://www.jianpujia.com/jianpu/442643.html"
IMG_A = "https://image.jianpujia.com/jianpudq/jianpu70/a.gif"
IMG_B = "https://image.jianpujia.com/jianpudq/jianpu70/b.gif"
GIF_BYTES = b"GIF89a" + b"\x00" * 32

# ---------------------------------------------------------------- fixtures
SEARCH_HTML = """<!doctype html>
<html><head><meta charset="utf-8">
<title>高级搜索 童话--简谱之家</title></head>
<body>
<nav>
  <a href="/">首页</a><a href="/jianpu/">简谱</a><a href="/jitapu/">吉他谱</a>
  <a href="/list/3094-0.html">C调</a>
</nav>
<ul>
  <li><a href="/jitapu/462654.html" title="童话吉他谱_光良_喀什怒放">童话吉他谱_光良</a></li>
  <li><a href="/jianpu/436573.html" title="童话_吴寅飞版简谱_光良演唱">童话_吴寅飞版简谱</a></li>
  <li><a href="/jianpu/436573.html" title="童话重复项">童话重复项</a></li>
  <li><a href="https://www.jianpujia.com/jianpu/442643.html" title="后来编配乐谱简谱">后来</a></li>
  <li><a href="https://evil.example.com/jianpu/999.html" title="外站链接">外站链接</a></li>
  <li><a href="javascript:alert(1)" title="脚本">脚本</a></li>
</ul>
</body></html>"""

DETAIL_HTML = """<!doctype html>
<html><head><meta charset="utf-8">
<title>童话_吴寅飞版简谱_光良演唱-免费下载-简谱之家</title></head>
<body>
  <img alt="封面" src="/skin/ecms195/images/logo.png">
  <img alt="第一页" width="730" src="https://image.jianpujia.com/jianpudq/jianpu70/a.gif">
  <img alt="第二页" width="730" src="https://image.jianpujia.com/jianpudq/jianpu70/b.gif">
  <img alt="外站图" src="https://evil.example.com/tracker.gif">
</body></html>"""

EMPTY_HTML = """<html><body><nav><a href="/jianpu/">简谱</a></nav>
<p>没有找到相关内容</p></body></html>"""


class FakeUpstream:
    """Stands in for ``score_sites._request``; records calls, serves fixtures."""

    def __init__(self):
        self.calls: list[dict] = []
        self.responses: dict[str, sites._HttpResponse] = {}
        self.errors: dict[str, Exception] = {}

    def __call__(self, method, url, *, data=None, headers=None,
                 allowed_hosts=None, max_bytes=sites.HTML_MAX_BYTES,
                 allowed_content_types=None, timeout=None,
                 follow_redirects=True, empty_content_length=False):
        self.calls.append({
            "method": method, "url": url, "data": dict(data or {}),
            "headers": dict(headers or {}),
            "allowed_hosts": tuple(allowed_hosts or ()),
            "max_bytes": max_bytes, "allowed_content_types": allowed_content_types,
            "follow_redirects": follow_redirects,
            "empty_content_length": empty_content_length,
        })
        if url in self.errors:
            raise self.errors[url]
        response = self.responses.get(url)
        if response is None:  # pragma: no cover - assertion aid
            raise AssertionError(f"unexpected upstream request: {url}")
        return response

    def count(self, needle: str = "") -> int:
        return sum(1 for c in self.calls if needle in c["url"])


def html_response(url: str, html: str) -> sites._HttpResponse:
    return sites._HttpResponse(
        status=200, url=url,
        headers={"content-type": "text/html; charset=utf-8"},
        body=html.encode("utf-8"))


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    """Every test runs with fake HTTP, no throttle and clean caches."""
    sites.reset_caches()
    monkeypatch.setattr(sites, "_MIN_INTERVAL", 0.0)
    fake = FakeUpstream()
    monkeypatch.setattr(sites, "_request", fake)
    yield fake
    sites.reset_caches()


@pytest.fixture
def client():
    app = FastAPI()
    install_error_handlers(app)
    app.include_router(router)
    return TestClient(app)


@pytest.fixture
def search_fixture(offline):
    # jianpujia: POST answers 302 -> result page; the explicit GET must carry
    # Content-Length: 0 (the real IIS origin returns 411 without it).
    offline.responses[SEARCH_URL] = sites._HttpResponse(
        302, SEARCH_URL, {"location": RESULT_URL}, b"")
    offline.responses[RESULT_URL] = html_response(RESULT_URL, SEARCH_HTML)
    offline.responses[DETAIL_436573] = html_response(DETAIL_436573, DETAIL_HTML)
    offline.responses[DETAIL_442643] = html_response(
        DETAIL_442643,
        DETAIL_HTML.replace("童话_吴寅飞版简谱_光良演唱", "后来编配乐谱简谱")
                   .replace("a.gif", "c.gif").replace("b.gif", "d.gif"))
    offline.responses["https://www.jianpujia.com/jitapu/462654.html"] = html_response(
        "https://www.jianpujia.com/jitapu/462654.html",
        DETAIL_HTML.replace("童话_吴寅飞版简谱_光良演唱", "童话吉他谱_光良_喀什怒放")
                   .replace("a.gif", "e.gif").replace("b.gif", "f.gif"))
    return offline


# ---------------------------------------------------------------- providers
def test_providers_expose_jianpujia_contract(client):
    body = client.get("/api/score-sites/providers").json()
    assert body["schema"] == sites.SCHEMA
    assert body["providers"], "at least one provider"
    jianpujia = body["providers"][0]
    assert jianpujia["id"] == "jianpujia"
    assert jianpujia["homepage"].startswith("https://www.jianpujia.com")
    assert jianpujia["searchable"] is True
    assert jianpujia["direct_image"] is True
    assert {k["id"] for k in jianpujia["kinds"]} == {"jianpu", "jitapu"}
    assert "版权" in jianpujia["license_note"]
    assert jianpujia["image_hosts"] == ["image.jianpujia.com"]
    # transport internals must not leak
    assert "search_url" not in jianpujia
    assert "search_form" not in jianpujia


# ---------------------------------------------------------------- search
def test_search_posts_the_expected_form_and_parses_results(client, search_fixture):
    body = client.get("/api/score-sites/search", params={
        "q": "童话", "source": "jianpujia", "kind": "jianpu", "limit": 12,
    }).json()

    post = [c for c in search_fixture.calls if c["method"] == "POST"]
    assert len(post) == 1
    assert post[0]["url"] == SEARCH_URL
    assert post[0]["data"] == {
        "show": "title", "tempid": "1", "tbname": "news", "mid": "1",
        "dopost": "search", "keyboard": "童话",
    }
    assert post[0]["follow_redirects"] is False, "302 must be captured manually"
    result_gets = [c for c in search_fixture.calls if c["url"] == RESULT_URL]
    assert len(result_gets) == 1
    assert result_gets[0]["method"] == "GET"
    assert result_gets[0]["empty_content_length"] is True
    assert result_gets[0]["headers"].get("Content-Length") == "0"
    assert body["query"] == "童话"
    assert body["kind"] == "jianpu"
    assert body["cached"] is False
    assert body["license_note"]
    # jitapu hit is filtered out; duplicate jianpu href is deduped; evil link ignored
    titles = [item["title"] for item in body["items"]]
    assert titles == ["童话_吴寅飞版简谱_光良演唱", "后来编配乐谱简谱"]
    item = body["items"][0]
    assert item["source"] == "jianpujia"
    assert item["kind"] == "jianpu"
    assert item["detail_url"] == DETAIL_436573
    # prefetched detail: local logo and evil host images are dropped
    assert item["image_urls"] == [IMG_A, IMG_B]
    assert item["image_count"] == 2
    assert item["detail_loaded"] is True
    assert item["downloadable"] is True


def test_search_kind_jitapu_only_returns_guitar_tabs(client, search_fixture):
    body = client.get("/api/score-sites/search", params={
        "q": "童话", "kind": "jitapu", "limit": 12,
    }).json()
    assert body["kind"] == "jitapu"
    assert body["items"]
    assert all(item["kind"] == "jitapu" for item in body["items"])
    assert all("/jitapu/" in item["detail_url"] for item in body["items"])


def test_search_limit_caps_item_count(client, search_fixture):
    body = client.get("/api/score-sites/search", params={
        "q": "童话", "kind": "all", "limit": 1,
    }).json()
    assert len(body["items"]) == 1


def test_empty_search_returns_warning_not_error(client, offline):
    offline.responses[SEARCH_URL] = sites._HttpResponse(
        302, SEARCH_URL, {"location": RESULT_URL}, b"")
    offline.responses[RESULT_URL] = html_response(RESULT_URL, EMPTY_HTML)
    resp = client.get("/api/score-sites/search", params={"q": "不存在的歌xyz"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["items"] == []
    assert body["warnings"] and "没有搜到" in body["warnings"][0]


def test_safe_redirect_handler_captures_location_without_following():
    handler = sites._SafeRedirectHandler({"www.jianpujia.com"}, follow=False)
    request = urllib.request.Request(SEARCH_URL, method="POST")
    with pytest.raises(sites._RedirectCaptured) as caught:
        handler.redirect_request(request, None, 302, "Found", {},
                                 "/e/search/result/?searchid=2201")
    assert caught.value.status == 302
    assert caught.value.url == RESULT_URL


def test_get_411_is_retried_once_with_content_length_zero(monkeypatch):
    class FakeResponse:
        status = 200

        def __init__(self, body):
            self._body = body
            self.headers = {"content-type": "text/html; charset=utf-8"}

        def read(self, size=-1):
            data, self._body = self._body, b""
            return data

        def geturl(self):
            return RESULT_URL

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    class FakeOpener:
        def __init__(self):
            self.requests = []

        def open(self, req, timeout=None):
            self.requests.append(req)
            if len(self.requests) == 1:
                raise urllib.error.HTTPError(
                    req.full_url, 411, "Length Required", {}, None)
            return FakeResponse(b"<html>ok</html>")

    opener = FakeOpener()
    monkeypatch.setattr(sites, "_resolve_hosts", lambda host: {"93.184.216.34"})
    monkeypatch.setattr(sites.urllib.request, "build_opener",
                        lambda *args, **kwargs: opener)
    response = REAL_REQUEST("GET", RESULT_URL,
                            allowed_hosts=("www.jianpujia.com",))
    assert response.body == b"<html>ok</html>"
    assert len(opener.requests) == 2
    headers = {k.lower(): v for k, v in opener.requests[1].headers.items()}
    assert headers.get("content-length") == "0"


def test_search_cache_is_used_for_repeat_queries(client, search_fixture):
    client.get("/api/score-sites/search", params={"q": "童话", "kind": "jianpu"})
    first_calls = len(search_fixture.calls)
    body = client.get("/api/score-sites/search",
                      params={"q": "童话", "kind": "jianpu"}).json()
    assert body["cached"] is True
    assert len(search_fixture.calls) == first_calls


def test_unknown_source_is_a_readable_400(client):
    resp = client.get("/api/score-sites/search", params={"q": "童话", "source": "evil"})
    assert resp.status_code == 400
    body = resp.json()
    assert body["code"] == "ERR_SCORE_SITE_SOURCE"
    assert "不支持" in body["message"]
    assert body["stage"] == "score-sites"


def test_empty_query_is_rejected(client):
    resp = client.get("/api/score-sites/search", params={"q": "   "})
    assert resp.status_code == 400
    assert resp.json()["code"] == "ERR_SCORE_SITE_QUERY"


def test_upstream_failure_maps_to_friendly_502(client, search_fixture):
    search_fixture.errors[SEARCH_URL] = sites.ScoreSiteError(
        "ERR_SCORE_SITE_UPSTREAM", 502, "连接简谱之家失败，请检查本站网络后重试",
        detail="timed out", retryable=True)
    resp = client.get("/api/score-sites/search", params={"q": "童话"})
    assert resp.status_code == 502
    body = resp.json()
    assert body["code"] == "ERR_SCORE_SITE_UPSTREAM"
    assert body["retryable"] is True
    assert "连接简谱之家失败" in body["message"]
    assert "Traceback" not in resp.text


def test_detail_endpoint_returns_image_array(client, search_fixture):
    resp = client.get("/api/score-sites/detail", params={"url": DETAIL_436573})
    assert resp.status_code == 200
    body = resp.json()
    assert body["item"]["image_urls"] == [IMG_A, IMG_B]
    assert body["item"]["image_count"] == 2
    assert body["item"]["title"] == "童话_吴寅飞版简谱_光良演唱"


def test_detail_rejects_non_whitelisted_hosts(client):
    for url in ("https://evil.example.com/jianpu/1.html",
                "https://www.jianpujia.com.evil.example.com/jianpu/1.html",
                "https://www.jianpujia.com/jianpu/1.php",
                "javascript:alert(1)"):
        resp = client.get("/api/score-sites/detail", params={"url": url})
        assert resp.status_code in (400, 403), url
        assert resp.json()["code"].startswith("ERR_SCORE_SITE")


def test_detail_url_normalization_upgrades_http(monkeypatch):
    provider = sites._PROVIDERS["jianpujia"]
    normalized = sites._normalize_detail_url(
        "http://jianpujia.com//jianpu//436573.html?from=list", provider)
    assert normalized == "https://www.jianpujia.com/jianpu/436573.html"


# ---------------------------------------------------------------- image proxy
def test_image_proxy_streams_whitelisted_image_and_caches(client, offline):
    offline.responses[IMG_A] = sites._HttpResponse(
        200, IMG_A, {"content-type": "image/gif"}, GIF_BYTES)
    first = client.get("/api/score-sites/image", params={"url": IMG_A})
    assert first.status_code == 200
    assert first.content == GIF_BYTES
    assert first.headers["content-type"].startswith("image/gif")
    assert first.headers["x-content-type-options"] == "nosniff"
    assert "max-age=600" in first.headers["cache-control"]
    calls = len(offline.calls)
    second = client.get("/api/score-sites/image", params={"url": IMG_A})
    assert second.content == GIF_BYTES
    assert len(offline.calls) == calls, "second request should hit the image cache"


@pytest.mark.parametrize("url", [
    "https://evil.example.com/a.gif",
    "https://image.jianpujia.com.evil.example.com/a.gif",
    "https://image.jianpujia.com@evil.example.com/a.gif",
    "http://image.jianpujia.com/a.gif",
    "https://image.jianpujia.com:8443/a.gif",
    "javascript:alert(1)",
])
def test_image_proxy_rejects_untrusted_urls(client, url):
    resp = client.get("/api/score-sites/image", params={"url": url})
    assert resp.status_code in (400, 403), (url, resp.status_code, resp.text)
    assert resp.json()["code"].startswith("ERR_SCORE_SITE")


def test_image_proxy_rejects_non_image_content_type(client, offline):
    offline.responses[IMG_A] = sites._HttpResponse(
        200, IMG_A, {"content-type": "text/html"}, b"<html>login</html>")
    resp = client.get("/api/score-sites/image", params={"url": IMG_A})
    assert resp.status_code == 415
    assert resp.json()["code"] == "ERR_SCORE_SITE_TYPE"


def test_image_proxy_rejects_oversized_image(client, offline):
    offline.errors[IMG_A] = sites.ScoreSiteError(
        "ERR_SCORE_SITE_SIZE", 413, "谱站文件超过大小限制，已拒绝下载")
    resp = client.get("/api/score-sites/image", params={"url": IMG_A})
    assert resp.status_code == 413
    assert resp.json()["code"] == "ERR_SCORE_SITE_SIZE"


def test_image_proxy_maps_upstream_404(client, offline):
    offline.errors[IMG_A] = sites.ScoreSiteError(
        "ERR_SCORE_SITE_NOT_FOUND", 404, "谱站页面或图片不存在（可能已下架）")
    resp = client.get("/api/score-sites/image", params={"url": IMG_A})
    assert resp.status_code == 404
    assert resp.json()["code"] == "ERR_SCORE_SITE_NOT_FOUND"


def test_image_filename_is_sanitized():
    assert sites.image_filename(IMG_A, "image/gif") == "a.gif"
    assert sites.image_filename("https://image.jianpujia.com/x.jpg?q=1",
                                "image/jpeg") == "x.jpg"
    assert sites.image_filename("https://image.jianpujia.com/", "image/png") == \
        "score-image.png"
    assert sites.image_filename("https://image.jianpujia.com/%2e%2e%2fsecret",
                                "image/gif") == "score-image.gif"


# ---------------------------------------------------------------- SSRF helpers
@pytest.mark.parametrize("address,public", [
    ("93.184.216.34", True),
    ("2001:4860:4860::8888", True),
    ("127.0.0.1", False),
    ("10.0.0.1", False),
    ("192.168.1.2", False),
    ("169.254.169.254", False),
    ("100.64.1.1", False),
    ("::1", False),
    ("not-an-ip", False),
])
def test_public_address_filter(address, public):
    assert sites._is_public_address(address) is public


def test_private_resolution_is_blocked(monkeypatch):
    monkeypatch.setattr(sites, "_resolve_hosts", lambda host: {"127.0.0.1"})
    with pytest.raises(sites.ScoreSiteError) as caught:
        sites._ensure_public_host("image.jianpujia.com")
    assert caught.value.status == 403
    assert caught.value.code == "ERR_SCORE_SITE_BLOCKED"


def test_public_resolution_passes(monkeypatch):
    monkeypatch.setattr(sites, "_resolve_hosts", lambda host: {"93.184.216.34"})
    sites._ensure_public_host("image.jianpujia.com")  # no raise
