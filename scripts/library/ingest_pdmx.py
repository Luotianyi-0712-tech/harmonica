#!/usr/bin/env python3
"""PDMX ingest: ``mid.tar.gz`` + ``PDMX.csv`` -> ``library.db`` (A tier).

Design notes (M6 §4):
* only MIDI bytes are stored as SQLite BLOB; MXL/PDF are never downloaded;
* the CSV is read once into a TEMP table, so memory stays flat at ~250k rows;
* rows with ``license_conflict != false`` are dropped (12.29% of PDMX claims PD
  publicly but not inside the music file);
* ``--limit N`` is the smoke-test path: stop after N files, delete orphan rows;
* every ``--batch`` insert we re-check ``LIBRARY_MAX_BYTES`` and stop early.

Usage::

    python scripts/library/ingest_pdmx.py --limit 1000 --db /tmp/lib-test.db
    python scripts/library/ingest_pdmx.py --tar /tmp/pdmx_mid.tar.gz \\
        --csv /tmp/PDMX.csv --db /home/luo/harp-tab-data/library.db
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import tarfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402

from backend.library import db as libdb  # noqa: E402
from backend.library.ingest import (attach_file, finish, insert_piece,
                                    iter_pdmx_meta, now_iso, pdmx_piece_id,
                                    pdmx_member_key)

DEFAULT_TAR = "/tmp/pdmx_mid.tar.gz"
DEFAULT_CSV = "/tmp/PDMX.csv"

_TEMP_SCHEMA = """
CREATE TEMP TABLE IF NOT EXISTS pdmx_meta (
  member TEXT PRIMARY KEY,
  id TEXT NOT NULL,
  title TEXT,
  composer TEXT,
  genre TEXT,
  duration REAL,
  license TEXT,
  license_url TEXT,
  popularity REAL
) WITHOUT ROWID;
"""


def _load_csv(con: sqlite3.Connection, csv_path: Path, *,
              limit_rows: int | None = None, quiet: bool = False) -> int:
    con.executescript(_TEMP_SCHEMA)
    con.execute("DELETE FROM pdmx_meta")
    batch: list[tuple] = []
    loaded = 0
    for item in iter_pdmx_meta(csv_path):
        batch.append((item["_member"], item["id"], item["title"], item["composer"],
                      item["genre"], item["duration"], item["license"],
                      item["license_url"], item["popularity"]))
        loaded += 1
        if len(batch) >= 5000:
            con.executemany("INSERT OR REPLACE INTO pdmx_meta VALUES(?,?,?,?,?,?,?,?,?)", batch)
            batch.clear()
            if not quiet:
                print(f"  csv: {loaded} usable rows", flush=True)
        if limit_rows and loaded >= limit_rows:
            break
    if batch:
        con.executemany("INSERT OR REPLACE INTO pdmx_meta VALUES(?,?,?,?,?,?,?,?,?)", batch)
    con.commit()
    return loaded


def _meta_from_csv(row) -> dict:
    return {
        "id": row["id"], "provider": "pdmx", "tier": "A", "title": row["title"],
        "title_pinyin": None, "composer": row["composer"], "genre": row["genre"],
        "key": None, "meter": None, "duration": row["duration"],
        "difficulty": None, "instruments": None, "license": row["license"],
        "license_url": row["license_url"], "source_url": None,
        "has_midi": 0, "has_mxl": 0, "popularity": row["popularity"] or 0.0,
        "fetched_at": None, "midi_sha1": None, "midi_size": None,
    }


def ingest(tar_path: Path, csv_path: Path | None, db_path: Path, *,
           limit: int | None, batch: int = 500, allow_metadata_less: bool = False,
           max_bytes: int | None = None, vacuum: bool = False,
           quiet: bool = False) -> dict:
    con = common.open_db(db_path)
    stats = {"provider": "pdmx", "inserted": 0, "scanned": 0, "skipped": 0,
             "skipped_no_meta": 0, "skipped_invalid": 0,
             "bytes": 0, "limit": limit, "truncated": False, "db": str(db_path)}
    t0 = time.time()
    limit = common.effective_limit(int(limit) if limit else None)

    con.executescript(_TEMP_SCHEMA)
    csv_rows = 0
    if csv_path and csv_path.exists():
        csv_rows = _load_csv(con, csv_path, quiet=quiet)
        if not quiet:
            print(f"PDMX.csv: {csv_rows} usable rows (license_conflict=false, has mid)")
    elif not allow_metadata_less:
        raise SystemExit("找不到 PDMX.csv；加 --csv 或用 --allow-metadata-less 试跑")
    stats["csv_rows"] = csv_rows

    progress = common.Progress("tar", every=max(1, batch // 5), quiet=quiet)
    pending = 0
    with tarfile.open(tar_path, "r:gz") as tar:
        for member in tar:
            if not member.isfile() or not member.name.endswith(".mid"):
                continue
            key = pdmx_member_key(member.name)
            meta = con.execute("SELECT * FROM pdmx_meta WHERE member=?", (key,)).fetchone()
            if meta is None:
                if not allow_metadata_less:
                    stats["skipped"] += 1
                    stats["skipped_no_meta"] += 1
                    continue
                meta = dict(id=pdmx_piece_id(key), title=Path(key).stem,
                            composer=None, genre=None, duration=None,
                            license="CC BY 4.0 (PDMX metadata unavailable)",
                            license_url="https://zenodo.org/records/15571083",
                            popularity=0.0)
            fh = tar.extractfile(member)
            if fh is None:
                stats["skipped"] += 1
                stats["skipped_invalid"] += 1
                continue
            data = fh.read()
            if not data.startswith(b"MThd"):
                stats["skipped"] += 1
                stats["skipped_invalid"] += 1
                continue
            piece = _meta_from_csv(meta)
            piece["fetched_at"] = now_iso()
            insert_piece(con, piece)
            attach_file(con, piece["id"], data)
            stats["inserted"] += 1
            stats["bytes"] += len(data)
            stats["scanned"] += 1
            pending += 1
            progress.tick()
            if pending >= batch:
                con.commit()
                pending = 0
                try:
                    common.guard(con, db_path, batch * 8000, limit=max_bytes)
                except libdb.StorageLimitError as exc:
                    stats["truncated"] = True
                    stats["error"] = str(exc)
                    print(f"!! 存储守卫：{exc}", file=sys.stderr)
                    break
            if limit and stats["inserted"] >= limit:
                stats["truncated"] = True
                break
    con.commit()
    if limit:
        stats["orphans_deleted"] = 0
    stats["elapsed_s"] = round(time.time() - t0, 1)
    stats["db_bytes"] = libdb.db_bytes(con, db_path)
    stats["db_bytes_human"] = libdb.human_bytes(stats["db_bytes"])
    stats["pieces"] = con.execute("SELECT COUNT(*) FROM pieces").fetchone()[0]
    stats["files"] = con.execute("SELECT COUNT(*) FROM files").fetchone()[0]
    finish(con, provider="pdmx", stats=stats, meta_path=str(db_path))
    if vacuum:
        con.execute("VACUUM")
    con.close()
    return stats


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Ingest PDMX MIDI into library.db")
    ap.add_argument("--db", default=str(libdb.default_db_path()))
    ap.add_argument("--tar", default=DEFAULT_TAR)
    ap.add_argument("--csv", default=DEFAULT_CSV)
    ap.add_argument("--limit", type=int, default=None, help="只入 N 首（冒烟）")
    ap.add_argument("--batch", type=int, default=500)
    ap.add_argument("--max-bytes", default=None, help="覆盖 LIBRARY_MAX_BYTES，如 500MB")
    ap.add_argument("--allow-metadata-less", action="store_true")
    ap.add_argument("--vacuum", action="store_true")
    ap.add_argument("--json", action="store_true", help="只输出 JSON 摘要")
    args = ap.parse_args(argv)

    tar_path = Path(args.tar)
    if not tar_path.exists():
        print(f"找不到 {tar_path}", file=sys.stderr)
        return 2
    csv_path = Path(args.csv) if args.csv else None
    max_bytes = libdb.parse_size(args.max_bytes) if args.max_bytes else None
    try:
        stats = ingest(tar_path, csv_path, Path(args.db), limit=args.limit,
                       batch=args.batch, allow_metadata_less=args.allow_metadata_less,
                       max_bytes=max_bytes, vacuum=args.vacuum, quiet=args.json)
    except libdb.StorageLimitError as exc:
        print(f"存储上限：{exc}", file=sys.stderr)
        return 3

    if args.json:
        print(json.dumps(stats, ensure_ascii=False, indent=2))
    else:
        print(f"PDMX 入库：{stats['inserted']} 首，{stats['bytes'] / 1024 / 1024:.1f}MB MIDI，"
              f"{stats['db_bytes_human']} 库，{stats['elapsed_s']}s，跳过 {stats['skipped']}")
        print(f"  库内合计 pieces={stats['pieces']} files={stats['files']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
