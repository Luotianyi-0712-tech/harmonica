#!/usr/bin/env python3
"""POP909 ingest: ``POP909.zip`` -> ``library.db`` (A tier, MIT).

POP909 ships 909 Chinese pop arrangements.  Each ``POP909/<id>/<id>.mid`` has
MELODY / BRIDGE / PIANO tracks, and ``index.xlsx`` carries the song name and
artist.  We ingest only the main arrangement (``versions/`` are covers of the
same song) so the library gets one named, convertible entry per song.

Usage::

    python scripts/library/ingest_pop909.py --zip /tmp/POP909.zip --dry-run
    python scripts/library/ingest_pop909.py --zip /tmp/POP909.zip \\
        --db /home/luo/harp-tab-data/library.db --report /tmp/pop909-report.json
"""
from __future__ import annotations

import argparse
import io
import json
import re
import sqlite3
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from backend.library import db as libdb  # noqa: E402
from backend.library.ingest import (attach_file, finish, insert_piece,  # noqa: E402
                                    now_iso)
from engine.parsing.midi import parse as parse_midi  # noqa: E402

PROVIDER = "pop909"
TIER = "A"
LICENSE = "MIT"
LICENSE_URL = "https://github.com/qingweisong/POP909-Dataset/blob/master/LICENSE"
SOURCE_URL = "https://github.com/qingweisong/POP909-Dataset"
GENRE = "中文流行"
CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
MAIN_RE = re.compile(r"^POP909/(\d{3})/\1\.mid$")
_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


def _cell_text(cell: ET.Element) -> str:
    if cell.get("t") == "inlineStr":
        return "".join(t.text or "" for t in cell.iter(f"{_NS}t")).strip()
    value = cell.find(f"{_NS}v")
    return (value.text or "").strip() if value is not None else ""


def read_index(zf: zipfile.ZipFile) -> dict[str, dict]:
    """Parse ``POP909/index.xlsx`` (inline strings) -> id -> metadata."""
    xlsx = zipfile.ZipFile(io.BytesIO(zf.read("POP909/index.xlsx")))
    sheet = ET.fromstring(xlsx.read("xl/worksheets/sheet1.xml"))
    rows: list[list[str]] = []
    for row in sheet.iter(f"{_NS}row"):
        rows.append([_cell_text(c) for c in row])
    if not rows:
        return {}
    header = [h.lower() for h in rows[0]]
    out: dict[str, dict] = {}
    for raw in rows[1:]:
        rec = {header[i]: (raw[i] if i < len(raw) else "") for i in range(len(header))}
        song_id = rec.get("song_id", "").strip()
        if not song_id:
            continue
        out[song_id] = {
            "title": rec.get("name", "") or song_id,
            "artist": rec.get("artist", "") or None,
            "beats": rec.get("num_beats_per_measure", ""),
        }
    return out


def ingest(zip_path: Path, db_path: Path, *, dry_run: bool = False,
           limit: int | None = None) -> dict:
    con = libdb.connect(db_path)
    con.execute("PRAGMA busy_timeout=60000")
    libdb.init_db(con)
    stats = {"provider": PROVIDER, "tier": TIER, "license": LICENSE,
             "zip": str(zip_path), "dry_run": dry_run, "scanned": 0,
             "inserted": 0, "invalid": 0, "skipped": 0, "cjk_titles": 0,
             "failures": []}
    with zipfile.ZipFile(zip_path) as zf:
        index = read_index(zf)
        names = [n for n in zf.namelist() if MAIN_RE.match(n)]
        names.sort()
        for name in names:
            song_id = MAIN_RE.match(name).group(1)
            meta = index.get(song_id, {})
            data = zf.read(name)
            stats["scanned"] += 1
            try:
                score = parse_midi(data)
                notes = sum(len(v.notes) for v in score.voices)
                if notes <= 0:
                    raise ValueError("no notes")
            except Exception as exc:  # noqa: BLE001 - report and continue
                stats["invalid"] += 1
                if len(stats["failures"]) < 50:
                    stats["failures"].append({"id": song_id, "error": str(exc)})
                continue
            title = (meta.get("title") or song_id).strip()
            if CJK_RE.search(title):
                stats["cjk_titles"] += 1
            stats["inserted"] += 1
            if dry_run:
                if limit and stats["inserted"] >= limit:
                    break
                continue
            piece_id = f"{PROVIDER}:{song_id}"
            piece = {
                "id": piece_id, "provider": PROVIDER, "tier": TIER,
                "title": title, "title_pinyin": None,
                "composer": meta.get("artist"), "genre": GENRE,
                "key": None, "meter": score.meter or None,
                "duration": None, "difficulty": None, "instruments": "MELODY/BRIDGE/PIANO",
                "license": LICENSE, "license_url": LICENSE_URL,
                "source_url": SOURCE_URL, "has_midi": 1, "has_mxl": 0,
                "popularity": 0.0, "fetched_at": now_iso(),
                "midi_sha1": None, "midi_size": len(data),
            }
            insert_piece(con, piece)
            attach_file(con, piece_id, data)
            if limit and stats["inserted"] >= limit:
                break
    if not dry_run:
        con.commit()
        counts = {r["provider"]: r["n"] for r in con.execute(
            "SELECT provider, COUNT(*) AS n FROM pieces GROUP BY provider")}
        stats["by_provider"] = counts
        stats["db_bytes"] = libdb.db_bytes(con, db_path)
        stats["db_bytes_human"] = libdb.human_bytes(stats["db_bytes"])
        stats["pieces"] = con.execute("SELECT COUNT(*) FROM pieces").fetchone()[0]
        finish(con, provider=PROVIDER, stats=stats)
    con.close()
    return stats


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Ingest POP909 MIDI into library.db")
    ap.add_argument("--zip", default="/tmp/POP909.zip")
    ap.add_argument("--db", default=str(libdb.default_db_path()))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--report", default=None)
    args = ap.parse_args(argv)
    stats = ingest(Path(args.zip), Path(args.db), dry_run=args.dry_run,
                   limit=args.limit)
    text = json.dumps(stats, ensure_ascii=False, indent=2)
    if args.report:
        Path(args.report).parent.mkdir(parents=True, exist_ok=True)
        Path(args.report).write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
