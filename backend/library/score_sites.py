"""Online score-site providers — server-side search, detail and image proxy.

Two providers: **简谱之家** (jianpujia.com) and **爱曲谱网** (2qupu.com). Both
need no login; 2qupu image hosts require a Referer header but otherwise the
same stdlib-only transport and safety rails apply:

* strict host allow-lists for page and image URLs (no arbitrary proxy),
* HTTPS-only, no credentials-in-URL, public-IP DNS check (basic SSRF guard),
* response size caps, timeouts, content-type allow-list,
* one global in-flight outbound request + a small min-interval throttle,
* 10-minute in-memory TTL caches for searches/details and a byte-bounded image
  cache. Nothing is ever written to disk (the task's "don't store files" rule).

Callers (``backend/routers/score_sites.py``) map :class:`ScoreSiteError` to the
project's unified ``ApiError`` JSON contract.
"""
from __future__ import annotations

import copy
import gzip
import http.cookiejar
import ipaddress
import re
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import OrderedDict
from dataclasses import dataclass
from html.parser import HTMLParser
from typing import Any, Iterable

from . import score_catalog

SCHEMA = "harp-score-sites/v1"

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
LICENSE_NOTE = (
    "仅限个人学习/研究使用；版权归原站与作者所有，本站不存储文件、不提供商业分发。"
)
NO_STORE_NOTE = "本站只做临时转交，不落盘、不建库。"

#: Bytes we are willing to buffer for an image response.
IMAGE_MAX_BYTES = 15 * 1024 * 1024
#: Search/detail HTML pages are tiny; cap them anyway.
HTML_MAX_BYTES = 4 * 1024 * 1024
DEFAULT_TIMEOUT = 12.0
IMAGE_TIMEOUT = 20.0
CACHE_TTL = 600.0  # 10 minutes
SEARCH_PREFETCH_DETAILS = 3
IMAGE_CONTENT_TYPES = frozenset({
    "image/gif", "image/png", "image/jpeg", "image/jpg", "image/webp",
    "image/bmp",
})
_CONTENT_TYPE_EXT = {
    "image/gif": ".gif", "image/png": ".png", "image/jpeg": ".jpg",
    "image/jpg": ".jpg", "image/webp": ".webp", "image/bmp": ".bmp",
}


class ScoreSiteError(Exception):
    """A user-presentable upstream/validation error.

    ``status`` is the HTTP status the router should return; ``code`` follows the
    project's ``ERR_*`` naming so the UI can branch on it.
    """

    def __init__(self, code: str, status: int, message: str, *,
                 detail: str = "", retryable: bool = False):
        super().__init__(message)
        self.code = code
        self.status = status
        self.message = message
        self.detail = detail
        self.retryable = retryable

    def to_dict(self) -> dict:
        return {"code": self.code, "message": self.message,
                "detail": self.detail, "retryable": self.retryable}


# ---------------------------------------------------------------------------
# provider registry (abstracted so a second site can be added without touching
# the router or the frontend contract)
# ---------------------------------------------------------------------------

_PROVIDERS: dict[str, dict[str, Any]] = {
    "jianpujia": {
        "id": "jianpujia",
        "label": "简谱之家",
        "homepage": "https://www.jianpujia.com/",
        "note": "无需登录；服务端搜索简谱/吉他谱并代理原图（每首 1-2 张）。",
        "license_note": LICENSE_NOTE,
        "searchable": True,
        "direct_image": True,
        "search_url": "https://www.jianpujia.com/e/search/index.php",
        "search_form": {
            "show": "title", "tempid": "1", "tbname": "news", "mid": "1",
            "dopost": "search",
        },
        "kinds": (
            {"id": "jianpu", "label": "简谱", "path": "/jianpu/"},
            {"id": "jitapu", "label": "吉他谱", "path": "/jitapu/"},
        ),
        "page_hosts": ("www.jianpujia.com", "jianpujia.com"),
        "image_hosts": ("image.jianpujia.com",),
        "referer": "https://www.jianpujia.com/",
    },
    "2qupu": {
        "id": "2qupu",
        "label": "爱曲谱网",
        "homepage": "https://www.2qupu.com/",
        "note": ("无需登录；搜索通俗/吉他/电子琴等曲谱，也可直接粘贴 "
                 "2qupu 详情页链接；原图在 file.2qupu.com，直链需带 Referer。"),
        "license_note": LICENSE_NOTE,
        "searchable": True,
        "direct_image": True,
        "search_url": "https://www.2qupu.com/index.php",
        "search_method": "GET",
        "search_params": {
            "m": "search", "c": "index", "a": "init",
            "typeid": "1", "siteid": "1",
        },
        "kinds": (
            {"id": "qupu", "label": "全部曲谱"},
            {"id": "jianpu", "label": "简谱"},
            {"id": "jitapu", "label": "吉他谱"},
        ),
        "page_hosts": ("www.2qupu.com", "2qupu.com"),
        "image_hosts": ("file.2qupu.com",),
        "referer": "https://www.2qupu.com/",
        "catalog": True,
        # /tongsu/20160927/5755.html, /jita/20220826/25013.html, ...
        "detail_path_re": re.compile(
            r"^/(?P<category>[a-z0-9-]+)/\d{8}/\d+\.html$", re.I),
    },
}


_2QUPU_CATEGORY_LABELS = {
    "minge": "民歌", "tongsu": "通俗", "meisheng": "美声", "hechang": "合唱",
    "shaoer": "少儿", "gangqin": "钢琴", "dianziqin": "电子琴",
    "shoufengqin": "手风琴", "sakesi": "萨克斯", "changdi": "长笛",
    "tongguan": "铜管", "dixiao": "笛箫", "guzhengguqin": "古筝古琴",
    "jita": "吉他", "hulusi": "葫芦丝", "erhu": "二胡", "pipa": "琵琶",
    "yangqin": "扬琴", "kouqin": "口琴", "tiqin": "提琴",
    "jiazigu": "架子鼓", "chiba": "尺八", "jingju": "京剧", "yueju": "越剧",
    "huangmeixi": "黄梅戏", "huaguxi": "花鼓戏", "yuju": "豫剧",
    "pingju": "评剧", "errenzhuan": "二人转", "kunqu": "昆曲",
    "xiju": "锡剧", "qita": "其他",
}


def _catalog_items(query: str, *, kind: str, limit: int) -> list[dict]:
    if not _PROVIDERS["2qupu"].get("catalog"):
        return []
    rows = score_catalog.search(query, kind=kind, limit=limit)
    items: list[dict] = []
    for row in rows:
        path = urllib.parse.urlsplit(row["detail_url"]).path or ""
        category = row.get("category", "")
        detail_url = row["detail_url"]
        stem = path.rsplit("/", 1)[-1].rsplit(".", 1)[0]
        item_kind = row.get("kind") or ("jitapu" if category == "jita" else "jianpu")
        items.append({
            "id": f"2qupu:{category}:{stem}",
            "title": row["title"],
            "source": "2qupu",
            "source_label": "爱曲谱网",
            "kind": item_kind,
            "kind_label": "吉他谱" if item_kind == "jitapu" else "简谱",
            "category": category,
            "category_label": _2QUPU_CATEGORY_LABELS.get(category, category),
            "composer": row.get("composer", ""),
            "performer": row.get("performer", ""),
            "detail_url": detail_url,
            "image_urls": [],
            "image_count": None,
            "detail_loaded": False,
            "downloadable": False,
            "license_note": LICENSE_NOTE,
        })
    return items


def _catalog_payload(provider: dict, query: str, kind: str,
                     items: list[dict], limit: int) -> dict:
    """Enrich local catalog hits with detail data and build the API payload."""
    warnings: list[str] = []
    prefetch = min(len(items), SEARCH_PREFETCH_DETAILS)
    detail_failures = 0
    for item in items[:prefetch]:
        try:
            detail_item = detail(item["detail_url"], source=provider["id"])
        except ScoreSiteError as exc:
            detail_failures += 1
            item["detail_error"] = exc.message
            continue
        item.update({
            "title": detail_item.get("title") or item["title"],
            "image_urls": detail_item.get("image_urls") or [],
            "image_count": detail_item.get("image_count"),
            "detail_loaded": True,
            "downloadable": bool(detail_item.get("image_urls")),
        })
    if detail_failures:
        warnings.append("部分曲谱的图片信息暂时没取到；点「在线识别」时会再试一次。")
    payload = {
        "schema": SCHEMA,
        "query": query,
        "source": provider["id"],
        "source_label": provider["label"],
        "kind": kind,
        "items": items,
        "warnings": warnings,
        "license_note": provider["license_note"],
        "store_note": NO_STORE_NOTE,
        "cached": False,
        "catalog_hits": True,
    }
    _SEARCH_CACHE.set((provider["id"], kind, query, limit), payload)
    return payload


def _provider(source: str) -> dict[str, Any]:
    pid = (source or "").strip().lower()
    provider = _PROVIDERS.get(pid)
    if provider is None:
        raise ScoreSiteError(
            "ERR_SCORE_SITE_SOURCE", 400,
            f"不支持的谱站：{source or '（空）'}",
            detail="目前接入简谱之家（jianpujia）和爱曲谱网（2qupu）")
    return provider


def providers() -> list[dict]:
    """Public provider descriptors (no transport internals)."""
    out = []
    for p in _PROVIDERS.values():
        out.append({
            "id": p["id"],
            "label": p["label"],
            "homepage": p["homepage"],
            "note": p["note"],
            "license_note": p["license_note"],
            "searchable": bool(p["searchable"]),
            "direct_image": bool(p["direct_image"]),
            "kinds": [dict(k) for k in p["kinds"]],
            "image_hosts": list(p["image_hosts"]),
            "catalog": score_catalog.status() if p.get("catalog") else None,
        })
    return out


# ---------------------------------------------------------------------------
# tiny TTL caches
# ---------------------------------------------------------------------------

class _TTLCache:
    def __init__(self, *, ttl: float = CACHE_TTL, max_entries: int = 128):
        self.ttl = ttl
        self.max_entries = max_entries
        self._data: OrderedDict[Any, tuple[float, Any]] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key: Any) -> Any | None:
        now = time.monotonic()
        with self._lock:
            hit = self._data.get(key)
            if hit is None:
                return None
            expires, value = hit
            if expires <= now:
                self._data.pop(key, None)
                return None
            self._data.move_to_end(key)
            return copy.deepcopy(value)

    def set(self, key: Any, value: Any) -> None:
        with self._lock:
            self._data[key] = (time.monotonic() + self.ttl, copy.deepcopy(value))
            self._data.move_to_end(key)
            while len(self._data) > self.max_entries:
                self._data.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()


class _ImageCache:
    """TTL cache with a total-byte budget (images can be large)."""

    def __init__(self, *, ttl: float = CACHE_TTL,
                 max_bytes: int = 48 * 1024 * 1024, max_entries: int = 64):
        self.ttl = ttl
        self.max_bytes = max_bytes
        self.max_entries = max_entries
        self._data: OrderedDict[str, tuple[float, dict]] = OrderedDict()
        self._total = 0
        self._lock = threading.Lock()

    def get(self, key: str) -> dict | None:
        now = time.monotonic()
        with self._lock:
            hit = self._data.get(key)
            if hit is None:
                return None
            expires, value = hit
            if expires <= now:
                self._data.pop(key, None)
                self._total -= len(value.get("content") or b"")
                return None
            self._data.move_to_end(key)
            return value

    def set(self, key: str, value: dict) -> None:
        size = len(value.get("content") or b"")
        if size > self.max_bytes:
            return  # too big to be worth pinning in RAM
        with self._lock:
            old = self._data.pop(key, None)
            if old is not None:
                self._total -= len(old[1].get("content") or b"")
            while self._data and (self._total + size > self.max_bytes
                                  or len(self._data) >= self.max_entries):
                _, evicted = self._data.popitem(last=False)
                self._total -= len(evicted.get("content") or b"")
            self._data[key] = (time.monotonic() + self.ttl, value)
            self._total += size

    def clear(self) -> None:
        with self._lock:
            self._data.clear()
            self._total = 0


_SEARCH_CACHE = _TTLCache()
_DETAIL_CACHE = _TTLCache()
_IMAGE_CACHE = _ImageCache()


def reset_caches() -> None:
    """Test hook: drop every cached upstream response."""
    _SEARCH_CACHE.clear()
    _DETAIL_CACHE.clear()
    _IMAGE_CACHE.clear()


# ---------------------------------------------------------------------------
# outbound HTTP (stdlib, allow-list + throttle + size caps)
# ---------------------------------------------------------------------------

#: Minimum spacing between outbound requests; keeps a search burst from hitting
#: the origin hard. Tests set this to 0.
_MIN_INTERVAL = 0.35
_LAST_REQUEST = 0.0
_HTTP_LOCK = threading.Lock()
_COOKIES = http.cookiejar.CookieJar()


@dataclass
class _HttpResponse:
    status: int
    url: str
    headers: dict[str, str]
    body: bytes

    def header(self, name: str, default: str = "") -> str:
        for key, value in self.headers.items():
            if key.lower() == name.lower():
                return value
        return default


class _RedirectCaptured(Exception):
    """Internal signal: ``follow_redirects=False`` hands the Location back."""

    def __init__(self, url: str, status: int):
        super().__init__(url)
        self.url = url
        self.status = status


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Allow-list redirects; optionally hand the Location back to the caller.

    简谱之家 answers the search POST with
    ``302 Location: result/?searchid=...``. The followed ``GET`` needs
    ``Content-Length: 0`` or IIS replies ``411 Length Required``, so the search
    flow captures this redirect and performs that GET explicitly (see
    ``_request(..., follow_redirects=False)`` and :func:`search`).
    """

    def __init__(self, allowed_hosts: Iterable[str], follow: bool = True):
        super().__init__()
        self.allowed_hosts = {h.lower() for h in allowed_hosts}
        self.follow = follow

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        absolute = urllib.parse.urljoin(req.full_url, newurl)
        parts = urllib.parse.urlsplit(absolute)
        host = (parts.hostname or "").lower()
        if parts.scheme != "https" or host not in self.allowed_hosts:
            raise ScoreSiteError(
                "ERR_SCORE_SITE_REDIRECT", 502,
                "谱站返回了不受信任的跳转，已中止",
                detail=f"redirect -> {parts.scheme}://{host}")
        if not self.follow:
            raise _RedirectCaptured(absolute, int(code))
        return super().redirect_request(req, fp, code, msg, headers, absolute)


def _assert_https(url: str) -> urllib.parse.SplitResult:
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https":
        raise ScoreSiteError("ERR_SCORE_SITE_URL", 400,
                             "只允许 https 的谱站地址")
    if not parts.hostname:
        raise ScoreSiteError("ERR_SCORE_SITE_URL", 400, "谱站地址缺少域名")
    if parts.username or parts.password:
        raise ScoreSiteError("ERR_SCORE_SITE_URL", 403,
                             "谱站地址不允许携带用户名/密码")
    try:
        port = parts.port
    except ValueError:
        raise ScoreSiteError("ERR_SCORE_SITE_URL", 400, "谱站地址端口无效")
    if port not in (None, 443):
        raise ScoreSiteError("ERR_SCORE_SITE_URL", 403,
                             "谱站地址只允许默认 https 端口")
    return parts


def _resolve_hosts(host: str) -> set[str]:
    """Resolve ``host`` (test seam: monkeypatched to avoid real DNS)."""
    infos = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    return {info[4][0] for info in infos if info[4]}


def _is_public_address(raw: str) -> bool:
    try:
        ip = ipaddress.ip_address(raw)
    except ValueError:
        return False
    if ip.version == 6 and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    if (ip.is_private or ip.is_loopback or ip.is_link_local
            or ip.is_multicast or ip.is_reserved or ip.is_unspecified):
        return False
    # CGNAT / shared address space (not ``is_private`` on every Python build).
    if ip.version == 4 and ip in ipaddress.ip_network("100.64.0.0/10"):
        return False
    return True


def _ensure_public_host(host: str) -> None:
    """Basic SSRF guard: the allow-listed host must resolve to a public IP."""
    host = (host or "").lower().rstrip(".")
    if not host:
        raise ScoreSiteError("ERR_SCORE_SITE_URL", 400, "谱站地址缺少域名")
    try:
        addresses = _resolve_hosts(host)
    except OSError as exc:
        raise ScoreSiteError(
            "ERR_SCORE_SITE_UPSTREAM", 502,
            f"无法解析谱站域名：{host}", detail=str(exc)[:200],
            retryable=True) from exc
    if not addresses:
        raise ScoreSiteError("ERR_SCORE_SITE_UPSTREAM", 502,
                             f"无法解析谱站域名：{host}", retryable=True)
    if any(not _is_public_address(addr) for addr in addresses):
        raise ScoreSiteError(
            "ERR_SCORE_SITE_BLOCKED", 403,
            "谱站地址解析到内网地址，已按安全策略拒绝",
            detail=f"host={host}")


def _throttle() -> None:
    global _LAST_REQUEST
    wait = _MIN_INTERVAL - (time.monotonic() - _LAST_REQUEST)
    if wait > 0:
        time.sleep(wait)
    _LAST_REQUEST = time.monotonic()


def _read_limited(resp, max_bytes: int) -> bytes:
    try:
        declared = int(resp.headers.get("content-length") or 0)
    except (TypeError, ValueError):
        declared = 0
    if declared and declared > max_bytes:
        raise ScoreSiteError("ERR_SCORE_SITE_SIZE", 413,
                             "谱站文件超过大小限制，已拒绝下载",
                             detail=f"content-length={declared} > {max_bytes}")
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = resp.read(64 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise ScoreSiteError("ERR_SCORE_SITE_SIZE", 413,
                                 "谱站文件超过大小限制，已拒绝下载",
                                 detail=f">{max_bytes} bytes")
        chunks.append(chunk)
    return b"".join(chunks)


def _request(method: str, url: str, *, data: dict[str, str] | None = None,
             headers: dict[str, str] | None = None,
             allowed_hosts: Iterable[str] | None = None,
             max_bytes: int = HTML_MAX_BYTES,
             allowed_content_types: Iterable[str] | None = None,
             timeout: float = DEFAULT_TIMEOUT,
             follow_redirects: bool = True,
             empty_content_length: bool = False) -> _HttpResponse:
    """One allow-listed HTTPS request, serialized against other outbound calls.

    ``follow_redirects=False`` returns the ``3xx`` response with its ``location``
    header instead of following it. The search flow uses that to get
    ``searchid`` and then performs the result GET with ``Content-Length: 0``
    (简谱之家/IIS answers a header-less redirected GET with ``411``). As a
    belt-and-braces fallback, a ``411`` on a GET is retried once with the same
    header.
    """
    parts = _assert_https(url)
    host = (parts.hostname or "").lower().rstrip(".")
    allowed = {h.lower() for h in (allowed_hosts or (host,))}
    if host not in allowed:
        raise ScoreSiteError("ERR_SCORE_SITE_HOST", 403,
                             "该谱站域名不在允许列表中",
                             detail=f"host={host}")
    _ensure_public_host(host)

    payload = None
    if data is not None:
        payload = urllib.parse.urlencode(data).encode("utf-8")
    req_headers = {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.6",
        "Accept-Encoding": "gzip",
        "Referer": "https://www.jianpujia.com/",
    }
    if payload is not None:
        req_headers["Content-Type"] = "application/x-www-form-urlencoded"
    if empty_content_length:
        req_headers["Content-Length"] = "0"
    if headers:
        req_headers.update(headers)

    with _HTTP_LOCK:
        for attempt in range(2):
            _throttle()
            attempt_headers = dict(req_headers)
            if attempt == 1:
                attempt_headers["Content-Length"] = "0"
            opener = urllib.request.build_opener(
                urllib.request.HTTPCookieProcessor(_COOKIES),
                _SafeRedirectHandler(allowed, follow=follow_redirects),
            )
            request = urllib.request.Request(url, data=payload,
                                             headers=attempt_headers,
                                             method=method.upper())
            try:
                with opener.open(request, timeout=timeout) as resp:
                    final = urllib.parse.urlsplit(resp.geturl())
                    if final.scheme != "https" or (final.hostname or "").lower() not in allowed:
                        raise ScoreSiteError("ERR_SCORE_SITE_REDIRECT", 502,
                                             "谱站返回了不受信任的跳转，已中止")
                    content_type = (resp.headers.get("content-type") or "")
                    mime = content_type.split(";", 1)[0].strip().lower()
                    if allowed_content_types is not None:
                        allowed_types = {t.lower() for t in allowed_content_types}
                        if mime not in allowed_types:
                            raise ScoreSiteError(
                                "ERR_SCORE_SITE_TYPE", 415,
                                "谱站返回了非图片内容，已拒绝",
                                detail=f"content-type={mime or 'unknown'}")
                    body = _read_limited(resp, max_bytes)
                    encoding = (resp.headers.get("content-encoding") or "").lower()
                    if encoding == "gzip" or body[:2] == b"\x1f\x8b":
                        try:
                            body = gzip.decompress(body)
                        except (OSError, EOFError) as exc:
                            raise ScoreSiteError(
                                "ERR_SCORE_SITE_UPSTREAM", 502,
                                "谱站返回了损坏的压缩内容",
                                detail=str(exc)[:120]) from exc
                        if len(body) > max_bytes:
                            raise ScoreSiteError(
                                "ERR_SCORE_SITE_TOO_LARGE", 413,
                                "谱站解压后的内容超过大小上限")
                    return _HttpResponse(
                        status=int(getattr(resp, "status", 200) or 200),
                        url=resp.geturl(),
                        headers={k.lower(): v for k, v in resp.headers.items()},
                        body=body)
            except _RedirectCaptured as captured:
                return _HttpResponse(
                    status=captured.status, url=captured.url,
                    headers={"location": captured.url}, body=b"")
            except urllib.error.HTTPError as exc:
                code = int(exc.code or 502)
                if (code == 411 and attempt == 0
                        and method.upper() == "GET"
                        and not empty_content_length):
                    try:
                        exc.close()
                    except Exception:  # pragma: no cover - defensive
                        pass
                    continue  # retry the same URL with Content-Length: 0
                if code == 404:
                    msg = "谱站页面或图片不存在（可能已下架）"
                    err_code, status = "ERR_SCORE_SITE_NOT_FOUND", 404
                elif code == 429:
                    msg = "谱站限流，请稍后再试"
                    err_code, status = "ERR_SCORE_SITE_RATE_LIMIT", 429
                elif code == 411:
                    msg = "谱站要求带 Content-Length 的请求（411），重试后仍失败"
                    err_code, status = "ERR_SCORE_SITE_UPSTREAM", 502
                elif 300 <= code < 400:
                    msg = "谱站跳转异常，已中止"
                    err_code, status = "ERR_SCORE_SITE_REDIRECT", 502
                else:
                    msg = f"谱站返回异常状态（HTTP {code}）"
                    err_code, status = "ERR_SCORE_SITE_UPSTREAM", 502
                raise ScoreSiteError(err_code, status, msg,
                                     detail=f"upstream status={code}",
                                     retryable=code >= 500 or code == 429) from exc
            except ScoreSiteError:
                raise
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                reason = getattr(exc, "reason", exc)
                raise ScoreSiteError(
                    "ERR_SCORE_SITE_UPSTREAM", 502,
                    "连接简谱之家失败，请检查本站网络后重试",
                    detail=str(reason)[:200], retryable=True) from exc
        raise ScoreSiteError(  # pragma: no cover - defensive
            "ERR_SCORE_SITE_UPSTREAM", 502,
            "连接简谱之家失败，请检查本站网络后重试", retryable=True)


def _decode_html(body: bytes, headers: dict[str, str]) -> str:
    charset = ""
    content_type = ""
    for key, value in headers.items():
        if key.lower() == "content-type":
            content_type = value
            break
    match = re.search(r"charset=([\w-]+)", content_type, re.I)
    if match:
        charset = match.group(1)
    else:
        match = re.search(rb'charset=["\']?([\w-]+)', body[:2048], re.I)
        if match:
            charset = match.group(1).decode("ascii", "ignore")
    for encoding in (charset, "utf-8", "gb18030"):
        if not encoding:
            continue
        try:
            return body.decode(encoding)
        except (UnicodeDecodeError, LookupError):
            continue
    return body.decode("utf-8", "replace")


# ---------------------------------------------------------------------------
# HTML parsing
# ---------------------------------------------------------------------------

_RESULT_HREF = re.compile(
    r"^/(jianpu|jitapu)/(\d+)\.html$", re.I)
_TITLE_SUFFIX = re.compile(
    r"\s*(?:[-_|—]\s*)?(?:免费下载|曲谱打印和下载|简谱之家|简谱网)\s*$")


class _SearchParser(HTMLParser):
    """Collect ``<a>`` links from the ecms search result page."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links: list[dict[str, str]] = []
        self._active: dict[str, Any] | None = None

    def handle_starttag(self, tag, attrs):
        if tag.lower() != "a":
            return
        href = dict(attrs).get("href") or ""
        self._active = {"href": href, "title": dict(attrs).get("title") or "",
                        "text": []}

    def handle_data(self, data):
        if self._active is not None:
            self._active["text"].append(data)

    def handle_endtag(self, tag):
        if tag.lower() == "a" and self._active is not None:
            self.links.append(self._active)
            self._active = None


class _DetailParser(HTMLParser):
    """Extract the page title and every ``<img>`` source from a detail page."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.h1 = ""
        self.image_srcs: list[str] = []
        self._in_title = False
        self._title_parts: list[str] = []
        self._in_h1 = False
        self._h1_parts: list[str] = []

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        values = dict(attrs)
        if tag == "title":
            self._in_title = True
        elif tag == "h1":
            self._in_h1 = True
        elif tag == "img":
            for key in ("src", "data-src", "data-original"):
                value = (values.get(key) or "").strip()
                if value:
                    self.image_srcs.append(value)
                    break

    def handle_data(self, data):
        if self._in_title:
            self._title_parts.append(data)
        if self._in_h1:
            self._h1_parts.append(data)

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag == "title":
            self._in_title = False
            self.title = "".join(self._title_parts).strip()
        elif tag == "h1":
            self._in_h1 = False
            self.h1 = "".join(self._h1_parts).strip()


def _clean_title(raw: str) -> str:
    text = re.sub(r"\s+", " ", raw or "").strip()
    # Detail pages often append two suffixes: "...-免费下载-简谱之家".
    for _ in range(3):
        stripped = _TITLE_SUFFIX.sub("", text)
        if stripped == text:
            break
        text = stripped
    return text.strip()[:160]


def _normalize_detail_url(url: str, provider: dict) -> str:
    raw = (url or "").strip()
    if not raw:
        raise ScoreSiteError("ERR_SCORE_SITE_URL", 400, "缺少谱站详情页地址")
    base = f"https://{provider['page_hosts'][0]}"
    if raw.startswith("/"):
        raw = base + raw
    parts = urllib.parse.urlsplit(raw)
    if parts.scheme not in ("http", "https"):
        raise ScoreSiteError("ERR_SCORE_SITE_URL", 400, "详情页地址格式不正确")
    host = (parts.hostname or "").lower().rstrip(".")
    if host not in provider["page_hosts"]:
        raise ScoreSiteError("ERR_SCORE_SITE_HOST", 403,
                             f"只允许{provider['label']}的详情页",
                             detail=f"host={host or 'unknown'}")
    if parts.username or parts.password:
        raise ScoreSiteError("ERR_SCORE_SITE_URL", 403,
                             "详情页地址不允许携带用户名/密码")
    try:
        port = parts.port
    except ValueError:
        raise ScoreSiteError("ERR_SCORE_SITE_URL", 400, "详情页地址端口无效")
    if port not in (None, 80, 443):
        raise ScoreSiteError("ERR_SCORE_SITE_URL", 403,
                             "详情页地址端口不在允许范围")
    path = re.sub(r"/+", "/", parts.path or "")
    path_re = provider.get("detail_path_re") or _RESULT_HREF
    if not path_re.match(path):
        raise ScoreSiteError(
            "ERR_SCORE_SITE_URL", 400,
            f"不是{provider['label']}支持的详情页地址",
            detail=f"path={path[:120]}")
    return base + path


def _normalize_image_url(url: str, provider: dict) -> str:
    raw = (url or "").strip()
    if not raw:
        raise ScoreSiteError("ERR_SCORE_SITE_URL", 400, "缺少图片地址")
    parts = urllib.parse.urlsplit(raw)
    if parts.scheme != "https":
        raise ScoreSiteError("ERR_SCORE_SITE_URL", 400,
                             "图片地址只允许 https")
    host = (parts.hostname or "").lower().rstrip(".")
    if host not in provider["image_hosts"]:
        raise ScoreSiteError(
            "ERR_SCORE_SITE_HOST", 403,
            "图片域名不在白名单内，已拒绝代理",
            detail=f"host={host or 'unknown'}")
    if parts.username or parts.password:
        raise ScoreSiteError("ERR_SCORE_SITE_URL", 403,
                             "图片地址不允许携带用户名/密码")
    try:
        port = parts.port
    except ValueError:
        raise ScoreSiteError("ERR_SCORE_SITE_URL", 400, "图片地址端口无效")
    if port not in (None, 443):
        raise ScoreSiteError("ERR_SCORE_SITE_URL", 403,
                             "图片地址端口不在允许范围")
    path = parts.path or ""
    if not path.startswith("/"):
        raise ScoreSiteError("ERR_SCORE_SITE_URL", 400, "图片地址路径不正确")
    if len(raw) > 600:
        raise ScoreSiteError("ERR_SCORE_SITE_URL", 400, "图片地址过长")
    return urllib.parse.urlunsplit(("https", host, path, parts.query, ""))


def parse_search_html(html: str, *, kind: str = "jianpu",
                      limit: int = 12) -> list[dict]:
    """Parse a jianpujia search-result page into ordered item dicts."""
    parser = _SearchParser()
    try:
        parser.feed(html or "")
        parser.close()
    except Exception:  # malformed HTML must not 500 the API
        pass
    kind = (kind or "jianpu").lower()
    if kind not in ("jianpu", "jitapu", "all"):
        raise ScoreSiteError("ERR_SCORE_SITE_KIND", 400,
                             f"不支持的谱类型：{kind}")
    seen: set[str] = set()
    items: list[dict] = []
    for link in parser.links:
        href = (link.get("href") or "").strip()
        href_path = href
        if href.startswith(("http://", "https://", "//")):
            parts = urllib.parse.urlsplit(href)
            if (parts.hostname or "").lower() not in ("www.jianpujia.com",
                                                      "jianpujia.com"):
                continue
            href_path = parts.path
        href_path = urllib.parse.urlsplit(href_path).path
        match = _RESULT_HREF.search(href_path)
        if not match:
            continue
        item_kind = match.group(1).lower()
        if kind != "all" and item_kind != kind:
            continue
        detail_url = f"https://www.jianpujia.com{match.group(0).lower()}"
        if detail_url in seen:
            continue
        seen.add(detail_url)
        raw_title = link.get("title") or "".join(link.get("text") or [])
        items.append({
            "id": f"jianpujia:{item_kind}:{match.group(2)}",
            "title": _clean_title(raw_title) or f"{item_kind} {match.group(2)}",
            "source": "jianpujia",
            "source_label": "简谱之家",
            "kind": item_kind,
            "kind_label": "简谱" if item_kind == "jianpu" else "吉他谱",
            "detail_url": detail_url,
            "image_urls": [],
            "image_count": None,
            "detail_loaded": False,
            "downloadable": False,
            "license_note": LICENSE_NOTE,
        })
        if len(items) >= max(1, min(24, int(limit))):
            break
    return items


def parse_2qupu_search_html(html: str, *, kind: str = "qupu",
                            limit: int = 12) -> list[dict]:
    """Parse an Aiqupu (2qupu.com) search-result page into item dicts.

    The page is a plain ``<ul class="list_box"><li><h5><a href="...">`` list.
    Only detail links matching ``detail_path_re`` are kept; artist/album links
    (``/hot/...``) and unrelated anchors are ignored.
    """
    provider = _PROVIDERS["2qupu"]
    path_re = provider["detail_path_re"]
    kind = (kind or "qupu").lower()
    if kind not in ("qupu", "jianpu", "jitapu", "all"):
        raise ScoreSiteError("ERR_SCORE_SITE_KIND", 400,
                             f"不支持的谱类型：{kind}")
    parser = _SearchParser()
    try:
        parser.feed(html or "")
        parser.close()
    except Exception:  # malformed HTML must not 500 the API
        pass
    seen: set[str] = set()
    items: list[dict] = []
    for link in parser.links:
        href = (link.get("href") or "").strip()
        if not href:
            continue
        absolute = urllib.parse.urljoin("https://www.2qupu.com/", href)
        parts = urllib.parse.urlsplit(absolute)
        if (parts.hostname or "").lower() not in provider["page_hosts"]:
            continue
        match = path_re.search(parts.path or "")
        if not match:
            continue
        category = (match.group("category") or "").lower()
        item_kind = "jitapu" if category == "jita" else "jianpu"
        if kind in ("jianpu", "jitapu") and item_kind != kind:
            continue
        detail_url = urllib.parse.urlunsplit(
            ("https", "www.2qupu.com", match.group(0), "", ""))
        if detail_url in seen:
            continue
        seen.add(detail_url)
        raw_title = link.get("title") or "".join(link.get("text") or [])
        title = _clean_title(raw_title) or f"{category} 曲谱"
        stem = (match.group(0).rsplit("/", 1)[-1] or "").rsplit(".", 1)[0]
        items.append({
            "id": f"2qupu:{category}:{stem}",
            "title": title,
            "source": "2qupu",
            "source_label": "爱曲谱网",
            "kind": item_kind,
            "kind_label": "吉他谱" if item_kind == "jitapu" else "简谱",
            "detail_url": detail_url,
            "image_urls": [],
            "image_count": None,
            "detail_loaded": False,
            "downloadable": False,
            "license_note": provider["license_note"],
        })
        if len(items) >= max(1, min(24, int(limit))):
            break
    return items


def parse_detail_html(html: str, *, detail_url: str = "",
                      provider: dict | None = None) -> dict:
    """Return title + allowed image URLs from a provider detail page."""
    provider = provider or _PROVIDERS["jianpujia"]
    parser = _DetailParser()
    try:
        parser.feed(html or "")
        parser.close()
    except Exception:
        pass
    image_urls: list[str] = []
    for src in parser.image_srcs:
        absolute = urllib.parse.urljoin(
            detail_url or f"https://{provider['page_hosts'][0]}/", src.strip())
        try:
            normalized = _normalize_image_url(absolute, provider)
        except ScoreSiteError:
            continue
        if normalized not in image_urls:
            image_urls.append(normalized)
        if len(image_urls) >= 10:
            break

    parts = urllib.parse.urlsplit(detail_url)
    path = parts.path or ""
    if provider["id"] == "2qupu":
        match = provider["detail_path_re"].search(path)
        category = (match.group("category").lower() if match else "qupu")
        kind = "jitapu" if category == "jita" else "jianpu"
        stem = (path.rsplit("/", 1)[-1] or "").rsplit(".", 1)[0]
        item_id = f"2qupu:{category}:{stem}"
        title = _clean_title(parser.h1 or parser.title)
    else:
        match = _RESULT_HREF.search(path)
        kind = match.group(1).lower() if match else "jianpu"
        item_id = f"jianpujia:{kind}:{match.group(2)}" if match else \
            f"jianpujia:{path}"
        title = _clean_title(parser.title)
    if not title:
        title = "未知曲谱"
    return {
        "id": item_id,
        "title": title,
        "source": provider["id"],
        "source_label": provider["label"],
        "kind": kind,
        "kind_label": "吉他谱" if kind == "jitapu" else "简谱",
        "detail_url": detail_url,
        "image_urls": image_urls,
        "image_count": len(image_urls),
        "detail_loaded": True,
        "downloadable": bool(image_urls),
        "license_note": provider["license_note"],
    }


# ---------------------------------------------------------------------------
# public operations
# ---------------------------------------------------------------------------

def search(q: str, *, source: str = "jianpujia", kind: str = "jianpu",
           limit: int = 12) -> dict:
    """Search a provider; returns ``{items, warnings, ...}``.

    The first few hits are enriched with their detail-page image URLs so the UI
    can show a real image count without a second click. Enrichment failures are
    warnings, never fatal.
    """
    query = re.sub(r"\s+", " ", (q or "").strip())
    if not query:
        raise ScoreSiteError("ERR_SCORE_SITE_QUERY", 400, "请输入搜索关键词")
    if len(query) > 80:
        raise ScoreSiteError("ERR_SCORE_SITE_QUERY", 400,
                             "搜索关键词过长（最多 80 个字符）")
    provider = _provider(source)
    if not provider["searchable"]:
        raise ScoreSiteError("ERR_SCORE_SITE_SOURCE", 400,
                             f"{provider['label']} 暂不支持在线搜索")
    kind = (kind or "jianpu").strip().lower()
    valid_kinds = {k["id"] for k in provider["kinds"]}
    if kind != "all" and kind not in valid_kinds:
        raise ScoreSiteError("ERR_SCORE_SITE_KIND", 400,
                             f"不支持的谱类型：{kind}")
    limit = max(1, min(24, int(limit)))
    cache_key = (provider["id"], kind, query, limit)
    cached = _SEARCH_CACHE.get(cache_key)
    if cached is not None:
        cached["cached"] = True
        return cached

    # 爱曲谱网 supports "paste the detail URL" as a search term: the page the
    # user found (e.g. /tongsu/20160927/5755.html) should work without knowing
    # the title. Detail fetching already validates host/path.
    if provider["id"] == "2qupu" and query.startswith(("http://", "https://")):
        try:
            item = detail(query, source=provider["id"])
        except ScoreSiteError as exc:
            raise ScoreSiteError(
                "ERR_SCORE_SITE_QUERY", 400,
                "这个曲谱链接无法识别，请贴爱曲谱网的详情页链接",
                detail=exc.message) from exc
        payload = {
            "schema": SCHEMA,
            "query": query,
            "source": provider["id"],
            "source_label": provider["label"],
            "kind": kind,
            "items": [item],
            "warnings": [],
            "license_note": provider["license_note"],
            "store_note": NO_STORE_NOTE,
            "cached": False,
        }
        _SEARCH_CACHE.set(cache_key, payload)
        return payload

    if provider["id"] == "2qupu":
        catalog = _catalog_items(query, kind=kind, limit=limit)
        if catalog:
            return _catalog_payload(provider, query, kind, catalog, limit)

    warnings: list[str] = []
    if provider.get("search_method") == "GET":
        params = dict(provider["search_params"])
        params["q"] = query
        result_url = provider["search_url"] + "?" + urllib.parse.urlencode(params)
        response = _request(
            "GET", result_url, allowed_hosts=provider["page_hosts"],
            max_bytes=HTML_MAX_BYTES,
            headers={"Referer": provider["referer"]})
        if not (200 <= response.status < 300):
            raise ScoreSiteError(
                "ERR_SCORE_SITE_UPSTREAM", 502,
                f"谱站搜索返回异常状态（HTTP {response.status}）",
                retryable=response.status >= 500)
        html = _decode_html(response.body, response.headers)
        items = parse_2qupu_search_html(html, kind=kind, limit=limit)
    else:
        form = dict(provider["search_form"])
        form["keyboard"] = query
        # Explicit POST -> Location -> GET chain: do not rely on urllib following
        # the 302, because the followed GET must carry ``Content-Length: 0``.
        response = _request(
            "POST", provider["search_url"], data=form,
            allowed_hosts=provider["page_hosts"], max_bytes=HTML_MAX_BYTES,
            follow_redirects=False,
            headers={"Referer": provider["referer"]})
        location = response.header("location")
        if location:
            result_url = urllib.parse.urljoin(provider["search_url"], location)
            response = _request(
                "GET", result_url, allowed_hosts=provider["page_hosts"],
                max_bytes=HTML_MAX_BYTES,
                headers={"Content-Length": "0",
                         "Referer": provider["referer"]},
                empty_content_length=True)
        elif not (200 <= response.status < 300):
            raise ScoreSiteError(
                "ERR_SCORE_SITE_UPSTREAM", 502,
                f"谱站搜索返回异常状态（HTTP {response.status}）",
                retryable=response.status >= 500)
        html = _decode_html(response.body, response.headers)
        items = parse_search_html(html, kind=kind, limit=limit)
    if not items:
        warnings.append(
            "没有搜到匹配曲谱。可换个更短的关键词，或切换「简谱/吉他谱」再试。")

    prefetch = min(len(items), SEARCH_PREFETCH_DETAILS)
    detail_failures = 0
    for item in items[:prefetch]:
        try:
            detail_item = detail(item["detail_url"], source=provider["id"])
        except ScoreSiteError as exc:
            detail_failures += 1
            item["detail_error"] = exc.message
            continue
        item.update({
            "title": detail_item.get("title") or item["title"],
            "image_urls": detail_item.get("image_urls") or [],
            "image_count": detail_item.get("image_count"),
            "detail_loaded": True,
            "downloadable": bool(detail_item.get("image_urls")),
        })
    if detail_failures:
        warnings.append(
            "部分曲谱的图片信息暂时没取到；点「在线识别」时会再试一次。")

    payload = {
        "schema": SCHEMA,
        "query": query,
        "source": provider["id"],
        "source_label": provider["label"],
        "kind": kind,
        "items": items,
        "warnings": warnings,
        "license_note": provider["license_note"],
        "store_note": NO_STORE_NOTE,
        "cached": False,
    }
    _SEARCH_CACHE.set(cache_key, payload)
    return payload


def detail(url: str, *, source: str = "jianpujia") -> dict:
    """Fetch and parse one detail page (cached 10 minutes)."""
    provider = _provider(source)
    detail_url = _normalize_detail_url(url, provider)
    cache_key = (provider["id"], detail_url)
    cached = _DETAIL_CACHE.get(cache_key)
    if cached is not None:
        return cached
    response = _request("GET", detail_url,
                        allowed_hosts=provider["page_hosts"],
                        max_bytes=HTML_MAX_BYTES,
                        headers={"Referer": provider["referer"]})
    html = _decode_html(response.body, response.headers)
    item = parse_detail_html(html, detail_url=detail_url, provider=provider)
    _DETAIL_CACHE.set(cache_key, item)
    return item


def fetch_image(url: str, *, source: str = "jianpujia") -> dict:
    """Download one allow-listed image; returns ``{content, content_type, url}``."""
    provider = _provider(source)
    image_url = _normalize_image_url(url, provider)
    cached = _IMAGE_CACHE.get(image_url)
    if cached is not None:
        return cached
    response = _request(
        "GET", image_url, allowed_hosts=provider["image_hosts"],
        max_bytes=IMAGE_MAX_BYTES,
        allowed_content_types=IMAGE_CONTENT_TYPES,
        timeout=IMAGE_TIMEOUT,
        headers={"Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
                 "Referer": provider["referer"]})
    mime = response.header("content-type").split(";", 1)[0].strip().lower()
    if mime not in IMAGE_CONTENT_TYPES:
        raise ScoreSiteError("ERR_SCORE_SITE_TYPE", 415,
                             "谱站返回了非图片内容，已拒绝",
                             detail=f"content-type={mime or 'unknown'}")
    value = {
        "content": response.body,
        "content_type": mime,
        "url": response.url,
        "bytes": len(response.body),
    }
    _IMAGE_CACHE.set(image_url, value)
    return value


def image_filename(url: str, content_type: str = "") -> str:
    """A safe ASCII attachment-ish filename for the proxied image."""
    path = urllib.parse.urlsplit(url).path
    name = path.rsplit("/", 1)[-1] if path else ""
    name = re.sub(r"[^A-Za-z0-9._-]+", "", name)[:80]
    if name and "." in name:
        return name
    ext = _CONTENT_TYPE_EXT.get((content_type or "").lower(), ".img")
    return f"score-image{ext}"


