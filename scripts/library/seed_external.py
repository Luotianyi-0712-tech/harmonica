#!/usr/bin/env python3
"""Seed ``external_links`` (B tier): curated origin pages + search templates.

No file is downloaded here and none is cached by the server: B rows only carry
``page_url`` / ``file_url`` so the browser opens the origin site.

* ``--imslp`` pulls work titles from the IMSLP MediaWiki API (metadata only,
  ``robots.txt`` allows ``/api.php``; we honour ``Crawl-delay: 2``).
* ``--from-json`` loads a hand-curated file ``{"links": [...]}``.
* The 3 origin-search cards are generated at request time by
  ``backend.library.external.search_cards`` (not stored).

Usage::

    python scripts/library/seed_external.py --imslp --limit 200 --db /tmp/lib-test.db
    python scripts/library/seed_external.py --from-json data/curated/external.json
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402

from backend.library import db as libdb  # noqa: E402
from backend.library.external import imslp_item, upsert_external  # noqa: E402

IMSLP_API = "https://imslp.org/api.php"
IMSLP_TERMS = (
    "Bach", "Beethoven", "Mozart", "Chopin", "Haydn", "Handel", "Schubert",
    "Schumann", "Brahms", "Debussy", "Satie", "Tchaikovsky", "Liszt",
    "Mendelssohn", "Vivaldi", "Purcell", "Rameau", "Scarlatti", "Grieg",
    "Dvorak",
)


def fetch_imslp(limit: int, *, sleep: float = 2.0, timeout: float = 30.0) -> list[dict]:
    items: dict[str, dict] = {}
    for term in IMSLP_TERMS:
        if len(items) >= limit:
            break
        query = urllib.parse.urlencode({
            "action": "query", "list": "search", "srsearch": term,
            "srlimit": 50, "srnamespace": 0, "format": "json",
        })
        try:
            data = common.json_get(f"{IMSLP_API}?{query}", timeout=timeout)
        except common.FetchError as exc:
            print(f"  !! IMSLP {term}: {exc}", file=sys.stderr)
            continue
        added = 0
        for hit in (data.get("query", {}) or {}).get("search", []) or []:
            item = imslp_item(hit.get("title", ""))
            if item and item["id"] not in items:
                items[item["id"]] = item
                added += 1
                if len(items) >= limit:
                    break
        print(f"  IMSLP [{term}] +{added}（累计 {len(items)}）", flush=True)
        time.sleep(max(1.0, sleep))
    return list(items.values())


def load_json(path: Path) -> list[dict]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    rows = raw.get("links", []) if isinstance(raw, dict) else raw
    out = []
    for row in rows:
        if not isinstance(row, dict) or not row.get("id"):
            continue
        row.setdefault("tier", "B")
        if not (row.get("page_url") or row.get("file_url")):
            continue
        out.append(row)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Seed B-tier external links")
    ap.add_argument("--db", default=str(libdb.default_db_path()))
    ap.add_argument("--imslp", action="store_true", help="从 IMSLP API 拉元数据标题")
    ap.add_argument("--from-json", default=None)
    ap.add_argument("--limit", type=int, default=200)
    ap.add_argument("--sleep", type=float, default=2.0)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    items: list[dict] = []
    if args.from_json:
        items.extend(load_json(Path(args.from_json)))
    if args.imslp:
        items.extend(fetch_imslp(args.limit, sleep=args.sleep))
    if not items:
        print("没有条目：加 --imslp 或 --from-json", file=sys.stderr)
        return 2

    seen: dict[str, dict] = {}
    for it in items:
        seen.setdefault(it["id"], it)
    items = list(seen.values())
    if args.dry_run:
        print(json.dumps(items[:10], ensure_ascii=False, indent=2))
        print(f"共 {len(items)} 条（dry-run，未写库）")
        return 0

    con = common.open_db(Path(args.db))
    n = upsert_external(con, items)
    con.commit()
    total = con.execute("SELECT COUNT(*) FROM external_links").fetchone()[0]
    con.close()
    print(f"external_links: 写入 {n} 条，库内合计 {total} 条（B 级只存链接，不抓文件）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
