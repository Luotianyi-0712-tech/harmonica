#!/usr/bin/env python
"""Index the 爱曲谱网 (2qupu.com) catalogue into a local metadata SQLite file.

The public site exposes category list tables with 20 scores per page:
``https://www.2qupu.com/<category>/<page>.html``. We crawl the leaf categories
(not the parent 声乐/器乐/戏曲 index pages, which duplicate their children),
store metadata only, and never download score images here. Images are fetched on
demand by the app's image proxy.

Usage::

    .venv/bin/python tools/index_2qupu.py                 # full build
    .venv/bin/python tools/index_2qupu.py --max-pages 2    # smoke build
    .venv/bin/python tools/index_2qupu.py --out /tmp/x.sqlite

The output defaults to the app's catalog path — ``<repo>/data/score_sites/2qupu.sqlite``,
or ``$HARP_DATA_DIR/score_sites/2qupu.sqlite`` when ``HARP_DATA_DIR`` is set
(override with ``--out`` or ``SCORE_SITE_CATALOG_DB``).
"""
from __future__ import annotations

import argparse
import gzip
import html as html_lib
import os
import re
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.library import score_catalog  # noqa: E402

BASE = "https://www.2qupu.com"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
      "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36")
CATEGORIES = [
    "minge", "tongsu", "meisheng", "hechang", "shaoer",
    "gangqin", "dianziqin", "shoufengqin", "sakesi", "changdi",
    "tongguan", "dixiao", "guzhengguqin", "jita", "hulusi",
    "erhu", "pipa", "yangqin", "kouqin", "tiqin", "jiazigu",
    "chiba", "jingju", "yueju", "huangmeixi", "huaguxi", "yuju",
    "pingju", "errenzhuan", "kunqu", "xiju", "qita",
]
CATEGORY_LABELS = {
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
_TAG = re.compile(r"<[^>]+>")
_ROW = re.compile(r"<tr[^>]*>(.*?)</tr>", re.S | re.I)
_TD2 = re.compile(r'<td[^>]*class="td2"[^>]*>\s*<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', re.S | re.I)
_TD3 = re.compile(r'<td[^>]*class="td3"[^>]*>(.*?)</td>', re.S | re.I)
_TD4 = re.compile(r'<td[^>]*class="td4"[^>]*>(.*?)</td>', re.S | re.I)
_TD5 = re.compile(r'<td[^>]*class="td5"[^>]*>(.*?)</td>', re.S | re.I)
_TD6 = re.compile(r'<td[^>]*class="td6"[^>]*>(.*?)</td>', re.S | re.I)
_TD7 = re.compile(r'<td[^>]*class="td7"[^>]*>(.*?)</td>', re.S | re.I)
_COUNT = re.compile(r'<a[^>]*class="a1"[^>]*>(\d+)条</a>')
_DETAIL = re.compile(r"^https://www\.2qupu\.com/[a-z0-9-]+/\d{8}/\d+\.html$", re.I)


def _clean(value: str) -> str:
    return html_lib.unescape(_TAG.sub("", value or "")).replace("\xa0", " ").strip()


def fetch(url: str, *, timeout: int = 25) -> str:
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml",
        "Accept-Encoding": "gzip",
        "Referer": BASE + "/",
    })
    last: Exception | None = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = resp.read()
                if (resp.headers.get("Content-Encoding") or "").lower() == "gzip":
                    body = gzip.decompress(body)
                return body.decode("utf-8", "replace")
        except Exception as exc:  # noqa: BLE001 - network is external
            last = exc
            time.sleep(0.5 * (attempt + 1))
    raise RuntimeError(f"fetch failed: {url}: {last}")


def parse_category(page_html: str, category: str) -> tuple[int, int, list[dict]]:
    count_match = _COUNT.search(page_html)
    total = int(count_match.group(1)) if count_match else 0
    pages = 1
    for n in re.findall(rf"/{re.escape(category)}/(\d+)\.html", page_html):
        pages = max(pages, int(n))
    rows: list[dict] = []
    seen: set[str] = set()
    for raw in _ROW.findall(page_html):
        m2 = _TD2.search(raw)
        if not m2:
            continue
        href = html_lib.unescape(m2.group(1)).strip()
        if not _DETAIL.match(href):
            continue
        if href in seen:
            continue
        seen.add(href)
        title = _clean(m2.group(2))
        if not title:
            continue
        rows.append({
            "detail_url": href,
            "title": title,
            "category": category,
            "kind": "jitapu" if category == "jita" else "jianpu",
            "lyricist": _clean(_TD4.search(raw).group(1)) if _TD4.search(raw) else "",
            "composer": _clean(_TD5.search(raw).group(1)) if _TD5.search(raw) else "",
            "performer": _clean(_TD6.search(raw).group(1)) if _TD6.search(raw) else "",
            "published": _clean(_TD7.search(raw).group(1)) if _TD7.search(raw) else "",
        })
    return total, pages, rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.environ.get("SCORE_SITE_CATALOG_DB",
                                                   score_catalog.DEFAULT_DB))
    ap.add_argument("--max-pages", type=int, default=0,
                    help="limit pages per category (smoke builds)")
    ap.add_argument("--max-categories", type=int, default=0)
    ap.add_argument("--categories", default="",
                    help="comma-separated category codes (default: all leaves)")
    ap.add_argument("--delay", type=float, default=0.15,
                    help="seconds between requests (be polite)")
    args = ap.parse_args()
    cats = CATEGORIES[:args.max_categories] if args.max_categories else CATEGORIES
    if args.categories:
        wanted = {c.strip() for c in args.categories.split(",") if c.strip()}
        cats = [c for c in cats if c in wanted]
    all_rows: list[dict] = []
    seen: set[str] = set()
    by_category: dict[str, int] = {}
    started = time.time()
    for index, category in enumerate(cats, 1):
        first_url = f"{BASE}/{category}/"
        html = fetch(first_url)
        total, pages, rows = parse_category(html, category)
        pages = min(pages, args.max_pages) if args.max_pages else pages
        print(f"[{index}/{len(cats)}] {category}: count={total} pages={pages} "
              f"first={len(rows)}", flush=True)
        for row in rows:
            if row["detail_url"] not in seen:
                seen.add(row["detail_url"])
                all_rows.append(row)
        for page in range(2, pages + 1):
            time.sleep(args.delay)
            page_html = fetch(f"{BASE}/{category}/{page}.html")
            _, _, more = parse_category(page_html, category)
            added = 0
            for row in more:
                if row["detail_url"] not in seen:
                    seen.add(row["detail_url"])
                    all_rows.append(row)
                    added += 1
            by_category[category] = by_category.get(category, 0) + added
            if page % 20 == 0:
                print(f"  {category} page {page}/{pages} +{added} total={len(all_rows)}",
                      flush=True)
        time.sleep(args.delay)
    count = score_catalog.build(all_rows, db_file=args.out,
                               categories=len(cats))
    elapsed = time.time() - started
    print(f"INDEXED {count} entries from {len(cats)} categories in {elapsed:.0f}s -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
