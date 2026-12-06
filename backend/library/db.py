"""SQLite store for the built-in score library (contracts.md §7.1).

One file holds metadata, the FTS5 index and the MIDI bytes (``files.data``),
so a backup is ``cp library.db`` and we never create 250k small files.

Environment:
    LIBRARY_DB         full path to the DB file (wins over HARP_DATA_DIR)
    HARP_DATA_DIR      data root, default ``<repo>/data``
                       → DB default ``<repo>/data/library.db``
    LIBRARY_MODE       ``standard`` (default) or ``lite``
    LIBRARY_MAX_BYTES  hard cap, default ``20GB`` (accepts ``20GB`` / ``2048MB``)
"""
from __future__ import annotations

import os
import re
import shutil
import sqlite3
from pathlib import Path

SCHEMA_VERSION = "harp-library/v1"
# Portable default: <repo>/data/library.db, or $HARP_DATA_DIR/library.db.
# $LIBRARY_DB (read in default_db_path) still wins when set explicitly.
REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.environ.get("HARP_DATA_DIR") or (REPO_ROOT / "data"))
DEFAULT_DB = str(DATA_DIR / "library.db")
DEFAULT_MAX_BYTES = 20 * 1024 ** 3
LITE_MAX_PIECES = 5000
MODES = ("lite", "standard")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS pieces (
  id TEXT PRIMARY KEY, provider TEXT NOT NULL, tier TEXT NOT NULL,
  title TEXT NOT NULL, title_pinyin TEXT, composer TEXT, genre TEXT,
  key TEXT, meter TEXT, duration REAL, difficulty TEXT, instruments TEXT,
  license TEXT, license_url TEXT, source_url TEXT,
  has_midi INTEGER, has_mxl INTEGER, popularity REAL DEFAULT 0,
  fetched_at TEXT, midi_sha1 TEXT, midi_size INTEGER
);
CREATE TABLE IF NOT EXISTS files (
  piece_id TEXT NOT NULL, format TEXT NOT NULL, data BLOB,
  sha1 TEXT, size INTEGER, PRIMARY KEY (piece_id, format)
);
CREATE VIRTUAL TABLE IF NOT EXISTS pieces_fts USING fts5(
  title, composer, genre, content='pieces', content_rowid='rowid',
  tokenize='unicode61 remove_diacritics 2'
);
CREATE TABLE IF NOT EXISTS external_links (
  id TEXT PRIMARY KEY, title TEXT, composer TEXT, source TEXT,
  page_url TEXT, file_url TEXT, license_note TEXT, query_url TEXT,
  tier TEXT DEFAULT 'B'
);
CREATE TABLE IF NOT EXISTS library_meta (key TEXT PRIMARY KEY, value TEXT);

CREATE INDEX IF NOT EXISTS idx_pieces_provider ON pieces(provider);
CREATE INDEX IF NOT EXISTS idx_pieces_tier ON pieces(tier);
CREATE INDEX IF NOT EXISTS idx_pieces_genre ON pieces(genre);
CREATE INDEX IF NOT EXISTS idx_ext_source ON external_links(source);

CREATE TRIGGER IF NOT EXISTS pieces_ai AFTER INSERT ON pieces BEGIN
  INSERT INTO pieces_fts(rowid, title, composer, genre)
  VALUES (new.rowid, new.title, new.composer, new.genre);
END;
CREATE TRIGGER IF NOT EXISTS pieces_ad AFTER DELETE ON pieces BEGIN
  INSERT INTO pieces_fts(pieces_fts, rowid, title, composer, genre)
  VALUES ('delete', old.rowid, old.title, old.composer, old.genre);
END;
CREATE TRIGGER IF NOT EXISTS pieces_au AFTER UPDATE ON pieces BEGIN
  INSERT INTO pieces_fts(pieces_fts, rowid, title, composer, genre)
  VALUES ('delete', old.rowid, old.title, old.composer, old.genre);
  INSERT INTO pieces_fts(rowid, title, composer, genre)
  VALUES (new.rowid, new.title, new.composer, new.genre);
END;
"""


class StorageLimitError(RuntimeError):
    """Raised when the library would grow past ``LIBRARY_MAX_BYTES``."""


def repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def parse_size(text: str | int | None) -> int:
    """``"20GB"`` -> bytes; plain integers pass through."""
    if text is None or text == "":
        return DEFAULT_MAX_BYTES
    if isinstance(text, int):
        return text
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*([kmgt]?i?b?)\s*", str(text), re.I)
    if not m:
        raise ValueError(f"无法解析容量：{text!r}（示例：20GB、2048MB）")
    value = float(m.group(1))
    unit = (m.group(2) or "").lower().rstrip("b").rstrip("i")
    mult = {"": 1, "k": 1024, "m": 1024 ** 2, "g": 1024 ** 3, "t": 1024 ** 4}[unit]
    return int(value * mult)


def max_bytes() -> int:
    return parse_size(os.environ.get("LIBRARY_MAX_BYTES") or DEFAULT_MAX_BYTES)


def library_mode() -> str:
    mode = (os.environ.get("LIBRARY_MODE") or "standard").strip().lower()
    return mode if mode in MODES else "standard"


def default_db_path() -> Path:
    return Path(os.environ.get("LIBRARY_DB") or DEFAULT_DB)


def connect(path: str | Path | None = None, *,
            create: bool = True) -> sqlite3.Connection:
    """Open the library DB. ``:memory:`` is supported for tests."""
    target = str(path) if path is not None else str(default_db_path())
    if target != ":memory:" and create:
        Path(target).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(target, timeout=30.0, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA synchronous=NORMAL")
    con.execute("PRAGMA busy_timeout=30000")
    return con


def init_db(con: sqlite3.Connection) -> None:
    con.executescript(_SCHEMA)
    con.execute("INSERT OR IGNORE INTO library_meta(key, value) VALUES('schema', ?)",
                (SCHEMA_VERSION,))
    con.commit()


def set_meta(con: sqlite3.Connection, key: str, value) -> None:
    con.execute("INSERT INTO library_meta(key, value) VALUES(?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, str(value)))


def get_meta(con: sqlite3.Connection, key: str, default=None):
    try:
        row = con.execute("SELECT value FROM library_meta WHERE key=?", (key,)).fetchone()
    except sqlite3.OperationalError:
        return default
    return row["value"] if row else default


def rebuild_fts(con: sqlite3.Connection) -> None:
    con.execute("INSERT INTO pieces_fts(pieces_fts) VALUES('rebuild')")
    con.commit()


def db_bytes(con: sqlite3.Connection, path: str | Path | None = None) -> int:
    """On-disk footprint including the WAL side file."""
    try:
        pages = int(con.execute("PRAGMA page_count").fetchone()[0])
        page_size = int(con.execute("PRAGMA page_size").fetchone()[0])
        total = pages * page_size
    except sqlite3.Error:  # pragma: no cover - closed/temporary DB
        total = 0
    if path and str(path) != ":memory:":
        p = Path(path)
        for suffix in ("", "-wal"):
            candidate = p.with_name(p.name + suffix)
            try:
                if candidate.exists():
                    total = max(total, candidate.stat().st_size)
            except OSError:
                pass
    return total


def storage_stats(con: sqlite3.Connection, path: str | Path | None = None) -> dict:
    pieces = con.execute("SELECT COUNT(*) FROM pieces").fetchone()[0]
    files = con.execute("SELECT COUNT(*) FROM files").fetchone()[0]
    midi_bytes = con.execute("SELECT COALESCE(SUM(size), 0) FROM files").fetchone()[0]
    external = con.execute("SELECT COUNT(*) FROM external_links").fetchone()[0]
    limit = max_bytes()
    used = db_bytes(con, path)
    by_provider = {r["provider"]: r["n"] for r in con.execute(
        "SELECT provider, COUNT(*) AS n FROM pieces GROUP BY provider ORDER BY n DESC")}
    free = 0
    if path and str(path) != ":memory:":
        try:
            free = shutil.disk_usage(Path(path).parent).free
        except OSError:
            free = 0
    return {
        "schema": SCHEMA_VERSION,
        "mode": library_mode(),
        "db_path": str(path or default_db_path()),
        "db_bytes": used,
        "max_bytes": limit,
        "max_bytes_human": human_bytes(limit),
        "db_bytes_human": human_bytes(used),
        "used_ratio": round(used / limit, 4) if limit else 0.0,
        "pieces": pieces,
        "files": files,
        "external_links": external,
        "midi_bytes": midi_bytes,
        "midi_bytes_human": human_bytes(midi_bytes),
        "by_provider": by_provider,
        "disk_free_bytes": free,
        "disk_free_human": human_bytes(free),
    }


def ensure_capacity(con: sqlite3.Connection, path: str | Path | None,
                    incoming: int = 0, *, limit: int | None = None) -> None:
    """Raise :class:`StorageLimitError` before we cross the hard cap."""
    limit = max_bytes() if limit is None else limit
    used = db_bytes(con, path)
    if used + max(0, incoming) > limit:
        raise StorageLimitError(
            f"曲库将超过上限 {human_bytes(limit)}（当前 {human_bytes(used)}，"
            f"待写入 {human_bytes(incoming)}）；已停止，可设 LIBRARY_MAX_BYTES 或 LIBRARY_MODE=lite")
    if path and str(path) != ":memory:":
        try:
            free = shutil.disk_usage(Path(path).parent).free
        except OSError:
            free = None
        if free is not None and free < incoming * 1.2 + 200 * 1024 ** 2:
            raise StorageLimitError(
                f"磁盘剩余 {human_bytes(free)}，不足以写入 {human_bytes(incoming)}")


def human_bytes(n: int | float | None) -> str:
    n = float(n or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024 or unit == "TB":
            return f"{n:.1f}{unit}" if unit != "B" else f"{int(n)}B"
        n /= 1024
    return f"{n:.1f}TB"
