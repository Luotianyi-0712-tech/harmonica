"""Local metadata catalog for online score sites.

The public search box is fine for one-off lookups, but a whole catalogue
(2qupu.com is ~27k scores across 30 categories) should be searchable locally:
fast, stable, and independent of the origin site's search quirks. This module
stores **metadata only** — title, detail URL, category, composer/lyricist/
performer, publish date. Images are still fetched on demand through the
provider's image proxy; nothing is downloaded permanently.

The catalog is built by ``tools/index_2qupu.py`` into a separate SQLite file
(``/home/luo/harp-tab-data/score_sites/2qupu.sqlite`` by default, override with
``SCORE_SITE_CATALOG_DB``). If the file does not exist, callers fall back to the
provider's upstream search, so deployment never depends on the index.
"""
from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_DB = str(
    Path(os.environ.get("HARP_DATA_DIR") or (Path(__file__).resolve().parents[2] / "data"))
    / "score_sites" / "2qupu.sqlite"
)
_SCHEMA = """
CREATE TABLE IF NOT EXISTS entries (
    id INTEGER PRIMARY KEY,
    detail_url TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT '',
    kind TEXT NOT NULL DEFAULT 'jianpu',
    lyricist TEXT NOT NULL DEFAULT '',
    composer TEXT NOT NULL DEFAULT '',
    performer TEXT NOT NULL DEFAULT '',
    published TEXT NOT NULL DEFAULT '',
    indexed_at TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_entries_title ON entries(title);
CREATE INDEX IF NOT EXISTS idx_entries_category ON entries(category);
CREATE INDEX IF NOT EXISTS idx_entries_kind ON entries(kind);
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def db_path() -> Path:
    return Path(os.environ.get("SCORE_SITE_CATALOG_DB") or DEFAULT_DB)


def _connect(readonly: bool = True) -> sqlite3.Connection | None:
    path = db_path()
    if not path.exists():
        return None
    if readonly:
        uri = f"file:{path}?mode=ro"
        conn = sqlite3.connect(uri, uri=True, timeout=2.0)
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(path, timeout=10.0)
    conn.row_factory = sqlite3.Row
    return conn


def status() -> dict[str, Any]:
    """Cheap public status for the provider descriptor."""
    path = db_path()
    if not path.exists():
        return {"available": False, "count": 0, "updated_at": ""}
    try:
        conn = _connect(readonly=True)
        if conn is None:
            return {"available": False, "count": 0, "updated_at": ""}
        try:
            count = int(conn.execute("SELECT COUNT(*) FROM entries").fetchone()[0])
            meta = {row["key"]: row["value"] for row in
                    conn.execute("SELECT key, value FROM meta")}
        finally:
            conn.close()
        updated = meta.get("updated_at", "")
        if not updated:
            updated = datetime.fromtimestamp(
                path.stat().st_mtime, tz=timezone.utc).isoformat(timespec="seconds")
        return {"available": True, "count": count, "updated_at": updated,
                "categories": int(meta.get("categories", "0") or 0)}
    except sqlite3.Error:
        return {"available": False, "count": 0, "updated_at": ""}


def search(query: str, *, kind: str = "qupu", limit: int = 24) -> list[dict[str, Any]]:
    """Substring search over title/composer/lyricist/performer.

    SQLite's FTS tokenizer is not useful for Chinese substring queries, and a
    27k-row LIKE scan is single-digit milliseconds, so keep it simple.
    """
    text = (query or "").strip()
    if not text:
        return []
    conn = _connect(readonly=True)
    if conn is None:
        return []
    like = f"%{text}%"
    clauses = ["(title LIKE ? OR composer LIKE ? OR lyricist LIKE ? OR performer LIKE ?)"]
    params: list[Any] = [like, like, like, like]
    if kind in ("jianpu", "jitapu"):
        clauses.append("kind = ?")
        params.append(kind)
    sql = (f"SELECT * FROM entries WHERE {' AND '.join(clauses)} "
           "ORDER BY published DESC, id ASC LIMIT ?")
    params.append(max(1, min(60, int(limit))))
    try:
        return [dict(row) for row in conn.execute(sql, params)]
    except sqlite3.Error:
        return []
    finally:
        conn.close()


def build(rows: list[dict[str, Any]], *, db_file: str | None = None,
          categories: int = 0) -> int:
    """Replace the catalog atomically; used by the indexer and tests."""
    target = Path(db_file or db_path())
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(target.suffix + ".tmp")
    if tmp.exists():
        tmp.unlink()
    conn = sqlite3.connect(tmp)
    try:
        conn.executescript(_SCHEMA)
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        conn.executemany(
            "INSERT OR REPLACE INTO entries "
            "(detail_url,title,category,kind,lyricist,composer,performer,published,indexed_at) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            [(r["detail_url"], r["title"], r.get("category", ""),
              r.get("kind", "jianpu"), r.get("lyricist", ""),
              r.get("composer", ""), r.get("performer", ""),
              r.get("published", ""), now) for r in rows])
        conn.execute("INSERT OR REPLACE INTO meta(key,value) VALUES ('updated_at',?)", (now,))
        conn.execute("INSERT OR REPLACE INTO meta(key,value) VALUES ('categories',?)",
                     (str(categories),))
        conn.commit()
    finally:
        conn.close()
    tmp.replace(target)
    return len(rows)


__all__ = ["DEFAULT_DB", "db_path", "status", "search", "build"]
