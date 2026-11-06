#!/usr/bin/env python3
"""Open Hymnal ingest (A tier, public-domain hymns, ships with the repo).

The whole MIDI set is one 336KB zip, so this runs offline after the first
download and is the backbone of ``LIBRARY_MODE=lite``.

Usage::

    python scripts/library/ingest_open_hymnal.py --db /tmp/lib-test.db
"""
from __future__ import annotations

import argparse
import io
import re
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402

from backend.library import db as libdb  # noqa: E402
from backend.library.ingest import attach_file, finish, insert_piece, now_iso  # noqa: E402
from backend.library.models import PROVIDERS  # noqa: E402

ZIP_URL = "http://openhymnal.org/OpenHymnal2014.06-midi.zip"
HOME = "http://openhymnal.org/"


_NUMBER_PREFIX = re.compile(r"^\s*\d{1,4}\s*[._\-\s]*")


def _title_of(name: str) -> str:
    stem = Path(name).stem
    stem = _NUMBER_PREFIX.sub("", stem, count=1)
    return " ".join(stem.replace("_", " ").split()) or Path(name).stem


def ingest_zip(data: bytes, db_path: Path, *, max_bytes: int | None = None) -> dict:
    con = common.open_db(db_path)
    stats = {"provider": "open_hymnal", "inserted": 0, "skipped": 0,
             "bytes": 0, "db": str(db_path)}
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise SystemExit(f"不是合法 zip：{exc}")
    names = [n for n in zf.namelist() if n.lower().endswith(".mid")]
    for name in names:
        blob = zf.read(name)
        if not blob.startswith(b"MThd"):
            stats["skipped"] += 1
            continue
        stem = Path(name).stem
        piece_id = f"openhymnal:{stem}"
        insert_piece(con, {
            "id": piece_id, "provider": "open_hymnal", "tier": "A",
            "title": _title_of(name), "title_pinyin": None,
            "composer": None, "genre": "hymn", "key": None, "meter": None,
            "duration": None, "difficulty": "easy", "instruments": "voice",
            "license": "Public Domain", "license_url": HOME,
            "source_url": HOME, "has_midi": 0, "has_mxl": 0,
            "popularity": 0.0, "fetched_at": now_iso(),
            "midi_sha1": None, "midi_size": None,
        })
        attach_file(con, piece_id, blob)
        stats["inserted"] += 1
        stats["bytes"] += len(blob)
    con.commit()
    stats["db_bytes"] = libdb.db_bytes(con, db_path)
    stats["db_bytes_human"] = libdb.human_bytes(stats["db_bytes"])
    stats["pieces"] = con.execute("SELECT COUNT(*) FROM pieces").fetchone()[0]
    finish(con, provider="open_hymnal", stats=stats, meta_path=str(db_path))
    con.close()
    return stats


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Ingest Open Hymnal MIDI zip")
    ap.add_argument("--db", default=str(libdb.default_db_path()))
    ap.add_argument("--url", default=ZIP_URL)
    ap.add_argument("--zip", default=None, help="本地 zip 路径（离线）")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    if args.zip:
        data = Path(args.zip).read_bytes()
    else:
        print(f"下载 {args.url} ...", flush=True)
        data = common.http_get(args.url, timeout=60.0)
        out = common.bundle_dir("open_hymnal")
        (out / "OpenHymnal-midi.zip").write_bytes(data)
        print(f"  已保存 {len(data)} 字节到 {out}")
    stats = ingest_zip(data, Path(args.db))
    if args.json:
        import json
        print(json.dumps(stats, ensure_ascii=False, indent=2))
    else:
        print(f"Open Hymnal 入库：{stats['inserted']} 首，{stats['bytes'] / 1024:.0f}KB，"
              f"{stats['db_bytes_human']} 库；{PROVIDERS['open_hymnal'].attribution}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
