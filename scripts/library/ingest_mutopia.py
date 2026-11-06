#!/usr/bin/env python3
"""Mutopia Project ingest (A tier, per-piece CC/PD licences).

Mutopia has no JSON API: the search table at
``/cgibin/make-table.cgi?searchingfor=<term>`` lists every matching piece with
its licence anchor, ``piece-info.cgi`` id and a direct ``ftp/.../*.mid`` URL.
We crawl a-z + 0-9 (union covers titles/composers), then fetch each MIDI at
1 request/second and write a LICENSE sidecar next to the bundled copy.

Usage::

    python scripts/library/ingest_mutopia.py --limit 20 --db /tmp/lib-test.db
    python scripts/library/ingest_mutopia.py --db /home/luo/harp-tab-data/library.db
"""
from __future__ import annotations

import argparse
import html as html_lib
import re
import sys
import time
from pathlib import Path
from urllib.parse import urljoin

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402

from backend.library import db as libdb  # noqa: E402
from backend.library.ingest import (attach_file, finish, insert_piece,
                                    normalize_license, now_iso, sha1_bytes)
from backend.library.models import PROVIDERS  # noqa: E402

BASE = "https://www.mutopiaproject.org/"
SEARCH = BASE + "cgibin/make-table.cgi?searchingfor={term}"
LICENSE_BASE = BASE + "legal.html#"

_ROW = re.compile(r"<tr\b[^>]*>(.*?)</tr>", re.S | re.I)
_TD = re.compile(r"<td\b[^>]*>(.*?)</td>", re.S | re.I)
_TAG = re.compile(r"<[^>]+>")
_MID = re.compile(r'href="([^"]+\.mid)"', re.I)
_LICENSE = re.compile(r"legal\.html#([a-z0-9]+)", re.I)
_INFO = re.compile(r"piece-info\.cgi\?id=(\d+)", re.I)


def _text(fragment: str) -> str:
    return " ".join(html_lib.unescape(_TAG.sub(" ", fragment or "")).split())


def parse_table(html: str) -> list[dict]:
    """Parse one Mutopia result table into piece dicts (pure, unit-testable).

    Each piece renders as four consecutive ``<tr>``: title/composer, metadata,
    source+licence+link, download links. We anchor on the row that carries the
    ``.mid`` link and look back for the licence/id/title.
    """
    rows = _ROW.findall(html or "")
    out: list[dict] = []
    seen: set[str] = set()
    for i, row in enumerate(rows):
        if ".mid" not in row.lower():
            continue
        mid_match = _MID.search(row)
        if not mid_match:
            continue
        mid_url = urljoin(BASE, html_lib.unescape(mid_match.group(1)))
        if mid_url in seen:
            continue
        seen.add(mid_url)
        window = rows[max(0, i - 4):i + 1]
        info_id = None
        license_key = None
        for prev in window:
            im = _INFO.search(prev)
            if im and info_id is None:
                info_id = im.group(1)
            lm = _LICENSE.search(prev)
            if lm and license_key is None:
                license_key = lm.group(1).lower()
        title = composer = ""
        if i >= 3:
            tds = _TD.findall(rows[i - 3])
            if tds:
                title = _text(tds[0])
            if len(tds) > 1:
                composer = _text(tds[1])
        if not title:
            title = Path(mid_url).stem.replace("_", " ")
        out.append({
            "mutopia_id": info_id or Path(mid_url).stem,
            "title": title,
            "composer": composer or None,
            "license": normalize_license(license_key, "Creative Commons (见原站)"),
            "license_url": (LICENSE_BASE + license_key) if license_key else BASE + "legal.html",
            "mid_url": mid_url,
            "source_url": (BASE + "cgibin/piece-info.cgi?id=" + info_id) if info_id else None,
        })
    return out


def discover(letters: str, *, limit: int | None, limiter: common.RateLimiter,
             timeout: float) -> list[dict]:
    pieces: dict[str, dict] = {}
    for term in letters:
        limiter.wait()
        try:
            page = common.http_get(SEARCH.format(term=term), timeout=timeout).decode(
                "utf-8", "replace")
        except common.FetchError as exc:
            print(f"  !! 目录页失败 {term}: {exc}", file=sys.stderr)
            continue
        new = 0
        for p in parse_table(page):
            if p["mid_url"] not in pieces:
                pieces[p["mid_url"]] = p
                new += 1
        print(f"  目录 [{term}] +{new}（累计 {len(pieces)}）", flush=True)
        if limit and len(pieces) >= limit:
            break
    return list(pieces.values())


def ingest(db_path: Path, *, limit: int | None = 2000, rate: float = 1.0,
           letters: str = "abcdefghijklmnopqrstuvwxyz0123456789",
           timeout: float = 30.0, max_bytes: int | None = None,
           write_sidecars: bool = True) -> dict:
    con = common.open_db(db_path)
    limit = common.effective_limit(limit)
    limiter = common.RateLimiter(rate)
    stats = {"provider": "mutopia", "found": 0, "inserted": 0, "failed": 0,
             "bytes": 0, "truncated": False, "db": str(db_path)}
    t0 = time.time()
    pieces = discover(letters, limit=limit, limiter=limiter, timeout=timeout)
    stats["found"] = len(pieces)
    bundle = common.bundle_dir("mutopia") if write_sidecars else None
    progress = common.Progress("mutopia", every=25)
    for p in pieces:
        if limit and stats["inserted"] >= limit:
            stats["truncated"] = True
            break
        limiter.wait()
        try:
            data = common.http_get(p["mid_url"], timeout=timeout)
        except common.FetchError as exc:
            stats["failed"] += 1
            print(f"  !! {p['title']}: {exc}", file=sys.stderr)
            continue
        if not data.startswith(b"MThd"):
            stats["failed"] += 1
            continue
        piece_id = f"mutopia:{p['mutopia_id']}"
        insert_piece(con, {
            "id": piece_id, "provider": "mutopia", "tier": "A",
            "title": p["title"], "title_pinyin": None, "composer": p["composer"],
            "genre": "classical", "key": None, "meter": None, "duration": None,
            "difficulty": None, "instruments": None, "license": p["license"],
            "license_url": p["license_url"], "source_url": p["source_url"],
            "has_midi": 0, "has_mxl": 0, "popularity": 0.0,
            "fetched_at": now_iso(), "midi_sha1": None, "midi_size": None,
        })
        attach_file(con, piece_id, data)
        stats["inserted"] += 1
        stats["bytes"] += len(data)
        progress.tick()
        if bundle is not None:
            common.write_sidecar(bundle, f"{p['mutopia_id']}.LICENSE.txt",
                f"{p['title']}\nComposer: {p['composer'] or 'unknown'}\n"
                f"License: {p['license']}\nLicense URL: {p['license_url']}\n"
                f"Source: {p['source_url'] or p['mid_url']}\n"
                f"MIDI: {p['mid_url']}\nSHA1: {sha1_bytes(data)}\n"
                f"Fetched: {now_iso()}\n\n"
                f"{PROVIDERS['mutopia'].attribution}\n")
        if stats["inserted"] % 200 == 0:
            con.commit()
            try:
                common.guard(con, db_path, 10 * 1024 ** 2, limit=max_bytes)
            except libdb.StorageLimitError as exc:
                stats["truncated"] = True
                stats["error"] = str(exc)
                print(f"!! 存储守卫：{exc}", file=sys.stderr)
                break
    con.commit()
    stats["elapsed_s"] = round(time.time() - t0, 1)
    stats["db_bytes"] = libdb.db_bytes(con, db_path)
    stats["db_bytes_human"] = libdb.human_bytes(stats["db_bytes"])
    stats["pieces"] = con.execute("SELECT COUNT(*) FROM pieces").fetchone()[0]
    finish(con, provider="mutopia", stats=stats, meta_path=str(db_path))
    con.close()
    return stats


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Ingest Mutopia MIDI into library.db")
    ap.add_argument("--db", default=str(libdb.default_db_path()))
    ap.add_argument("--limit", type=int, default=2000)
    ap.add_argument("--rate", type=float, default=1.0, help="请求间隔秒（默认 1.0）")
    ap.add_argument("--letters", default="abcdefghijklmnopqrstuvwxyz0123456789")
    ap.add_argument("--timeout", type=float, default=30.0)
    ap.add_argument("--max-bytes", default=None)
    ap.add_argument("--no-sidecars", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    max_bytes = libdb.parse_size(args.max_bytes) if args.max_bytes else None
    stats = ingest(Path(args.db), limit=args.limit, rate=args.rate,
                   letters=args.letters, timeout=args.timeout,
                   max_bytes=max_bytes, write_sidecars=not args.no_sidecars)
    if args.json:
        import json
        print(json.dumps(stats, ensure_ascii=False, indent=2))
    else:
        print(f"Mutopia 入库：{stats['inserted']}/{stats['found']} 首，"
              f"{stats['bytes'] / 1024:.0f}KB，{stats['elapsed_s']}s，失败 {stats['failed']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
