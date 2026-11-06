#!/usr/bin/env python3
"""Inspect / maintain ``library.db``: counts, size budget, FTS rebuild.

Usage::

    python scripts/library/build_index.py --db /tmp/lib-test.db --check
    python scripts/library/build_index.py --db ... --rebuild-fts --vacuum
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402

from backend.library import db as libdb  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Check or rebuild the library index")
    ap.add_argument("--db", default=str(libdb.default_db_path()))
    ap.add_argument("--check", action="store_true", help="打印统计并做一致性检查")
    ap.add_argument("--rebuild-fts", action="store_true")
    ap.add_argument("--vacuum", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    path = Path(args.db)
    if not path.exists():
        print(f"找不到 {path}", file=sys.stderr)
        return 2
    con = common.open_db(path)
    if args.rebuild_fts:
        libdb.rebuild_fts(con)
        print("FTS5 已重建")
    if args.vacuum:
        con.execute("VACUUM")
        print("VACUUM 完成")

    stats = libdb.storage_stats(con, path)
    providers = {r["provider"]: {"pieces": r["n"], "midi_bytes": r["midi"]}
                 for r in con.execute(
                     "SELECT provider, COUNT(*) AS n, COALESCE(SUM(midi_size),0) AS midi "
                     "FROM pieces GROUP BY provider")}
    fts_rows = con.execute("SELECT COUNT(*) FROM pieces_fts").fetchone()[0]
    fts_docsize = con.execute(
        "SELECT COUNT(*) FROM pieces_fts_data WHERE id = 1").fetchone()[0] \
        if con.execute("SELECT name FROM sqlite_master WHERE name='pieces_fts_data'").fetchone() \
        else None
    missing_files = con.execute(
        "SELECT COUNT(*) FROM pieces p WHERE p.has_midi=1 AND NOT EXISTS "
        "(SELECT 1 FROM files f WHERE f.piece_id=p.id AND f.format='midi')").fetchone()[0]
    stats.update({"providers": providers, "fts_rows": fts_rows,
                  "fts_blocks": fts_docsize, "pieces_missing_midi": missing_files,
                  "meta": {r["key"]: r["value"] for r in con.execute(
                      "SELECT key, value FROM library_meta ORDER BY key")}})
    if args.json:
        print(json.dumps(stats, ensure_ascii=False, indent=2))
    else:
        print(f"库：{stats['db_path']}  {stats['db_bytes_human']} / {stats['max_bytes_human']} "
              f"({stats['used_ratio'] * 100:.1f}%)  mode={stats['mode']}")
        print(f"  曲目 {stats['pieces']}  文件 {stats['files']}  "
              f"MIDI {stats['midi_bytes_human']}  外链 {stats['external_links']}  "
              f"FTS {stats['fts_rows']}")
        for pid, info in sorted(providers.items()):
            print(f"  - {pid}: {info['pieces']} 首 / {libdb.human_bytes(info['midi_bytes'])}")
        if missing_files:
            print(f"  !! {missing_files} 条 has_midi=1 但没有 BLOB")
        for k, v in stats["meta"].items():
            if k.startswith("ingest:") or k == "last_ingest_at":
                print(f"  meta {k} = {v[:160]}")
    con.close()
    return 0 if not missing_files else 1


if __name__ == "__main__":
    raise SystemExit(main())
