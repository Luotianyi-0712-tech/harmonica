"""Ingest helpers shared by ``scripts/library/*`` (PDMX / Mutopia / OpenHymnal)."""
from __future__ import annotations

import csv
import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

LICENSE_MAP = {
    "publicdomain": "Public Domain",
    "pd": "Public Domain",
    "cc0": "CC0 1.0",
    "cczero": "CC0 1.0",
    "cczero1.0": "CC0 1.0",
    "cca": "CC BY",
    "ccby": "CC BY",
    "ccasa": "CC BY-SA",
    "ccbysa": "CC BY-SA",
    "ccbync": "CC BY-NC",
    "ccbyncsa": "CC BY-NC-SA",
}


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def normalize_license(raw: str | None, fallback: str = "") -> str:
    if not raw:
        return fallback
    key = str(raw).strip().lower().replace(" ", "").replace("_", "").replace("-", "")
    if key in LICENSE_MAP:
        return LICENSE_MAP[key]
    if "public" in key and "domain" in key:
        return "Public Domain"
    return str(raw).strip()


def sha1_bytes(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()


def pdmx_member_key(value: str) -> str:
    """``./mid/1/2/x.mid`` and ``mid/1/2/x.mid`` -> ``mid/1/2/x.mid``."""
    key = (value or "").strip().replace("\\", "/")
    while key.startswith("./"):
        key = key[2:]
    return key


def pdmx_piece_id(member: str) -> str:
    """Stable id from the tar member: ``pdmx:<hash>`` (hash is the filename)."""
    stem = Path(member).stem
    return f"pdmx:{stem}"


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    value = str(value).strip()
    return None if value in ("", "NA", "N/A", "None", "nan") else value


def _to_float(value: str | None) -> float | None:
    try:
        f = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return round(f, 3) if f >= 0 else None


def iter_pdmx_meta(csv_path: str | Path):
    """Yield ingest-ready dicts from ``PDMX.csv`` for rows we may redistribute.

    Filter: ``license_conflict == false`` (12.29% of the corpus claims PD in the
    public metadata but not inside the file), a real ``mid`` path, and a
    non-empty title. MXL/PDF are ignored: MIDI is enough for the tab engine.
    """
    with open(csv_path, newline="", encoding="utf-8", errors="replace") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            mid = pdmx_member_key(row.get("mid") or "")
            if not mid.endswith(".mid"):
                continue
            if str(row.get("license_conflict") or "").strip().lower() not in ("false", "0", ""):
                continue
            title = _clean(row.get("title")) or _clean(row.get("song_name"))
            if not title:
                continue
            yield {
                "id": pdmx_piece_id(mid),
                "provider": "pdmx",
                "tier": "A",
                "title": title,
                "title_pinyin": None,
                "composer": _clean(row.get("composer_name")) or _clean(row.get("artist_name")),
                "genre": _clean(row.get("genres")),
                "key": None,
                "meter": None,
                "duration": _to_float(row.get("song_length.seconds")),
                "difficulty": None,
                "instruments": None,
                "license": normalize_license(row.get("license"), "Public Domain"),
                "license_url": _clean(row.get("license_url")),
                "source_url": None,
                "has_midi": 0,
                "has_mxl": 0,
                "popularity": _to_float(row.get("n_favorites")) or 0.0,
                "fetched_at": now_iso(),
                "midi_sha1": None,
                "midi_size": None,
                "_member": mid,
            }


def insert_piece(con: sqlite3.Connection, piece: dict) -> None:
    cols = ("id", "provider", "tier", "title", "title_pinyin", "composer",
            "genre", "key", "meter", "duration", "difficulty", "instruments",
            "license", "license_url", "source_url", "has_midi", "has_mxl",
            "popularity", "fetched_at", "midi_sha1", "midi_size")
    values = [piece.get(c) for c in cols]
    con.execute(
        f"INSERT INTO pieces({','.join(cols)}) VALUES({','.join('?' * len(cols))}) "
        "ON CONFLICT(id) DO UPDATE SET "
        + ",".join(f"{c}=excluded.{c}" for c in cols if c != "id"),
        values)


def attach_file(con: sqlite3.Connection, piece_id: str, data: bytes,
                fmt: str = "midi") -> None:
    digest = sha1_bytes(data)
    con.execute(
        "INSERT INTO files(piece_id, format, data, sha1, size) VALUES(?,?,?,?,?) "
        "ON CONFLICT(piece_id, format) DO UPDATE SET data=excluded.data, "
        "sha1=excluded.sha1, size=excluded.size",
        (piece_id, fmt, sqlite3.Binary(data), digest, len(data)))
    if fmt == "midi":
        con.execute(
            "UPDATE pieces SET has_midi=1, midi_sha1=?, midi_size=? WHERE id=?",
            (digest, len(data), piece_id))


def delete_orphan_pieces(con: sqlite3.Connection) -> int:
    """Remove metadata rows that never received a MIDI (``--limit`` runs)."""
    cur = con.execute(
        "DELETE FROM pieces WHERE has_midi = 0 "
        "AND NOT EXISTS (SELECT 1 FROM files f WHERE f.piece_id = pieces.id)")
    return cur.rowcount or 0


def finish(con: sqlite3.Connection, *, provider: str, stats: dict,
           meta_path: str | None = None) -> None:
    con.commit()
    payload = json.dumps(stats, ensure_ascii=False, sort_keys=True)
    con.execute("INSERT INTO library_meta(key, value) VALUES(?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (f"ingest:{provider}", payload))
    con.execute("INSERT INTO library_meta(key, value) VALUES(?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                ("last_ingest_at", now_iso()))
    if meta_path:
        con.execute("INSERT INTO library_meta(key, value) VALUES(?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                    (f"ingest:{provider}:path", meta_path))
    con.execute("PRAGMA optimize")
    con.commit()
