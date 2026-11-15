#!/usr/bin/env python3
"""Local purchased MIDI ingest: ``/home/luo/dsh/midi/extracted/*`` -> library.db.

The user bought several Chinese MIDI collections (250 lyric pop songs, 500
misc, 8k ringtones, 10k game tracks, 1k anime, ...). They are unpacked under
``--root`` (one directory per archive); this script turns them into A-tier
library pieces:

* ``provider = "local-midi"``, ``tier = "A"``, ``license = "本地购买·仅自用"``
* ``id = local-midi:<sha1[:16]>`` so a re-run is idempotent
* title: sibling ``OKPLAY`` ``.TXT`` first line (GBK/UTF-8/BOM) > film catalog
  ``目录.txt`` > filename stem
* composer: TXT second line artist or the ``港台歌曲/<artist>/`` folder
* genre: archive category (中文流行/游戏/铃声/古典...), or ZIP sub-category
* MIDI bytes are validated with ``engine.parsing.midi`` — the exact parser the
  converter uses — and stored as a SQLite BLOB in ``files.data``.

Duplicate bytes (same sha1 across archives, e.g. the 250 lyric pack is also
inside ``MIDI音頻.zip``) are collapsed; the copy with the best metadata wins.

Usage::

    python scripts/library/ingest_local_midi.py --dry-run --limit 300
    python scripts/library/ingest_local_midi.py --root /home/luo/dsh/midi/extracted \\
        --db /home/luo/harp-tab-data/library.db --report /tmp/local-midi-report.json
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402

from backend.library import db as libdb  # noqa: E402
from backend.library.ingest import (attach_file, finish, insert_piece,  # noqa: E402
                                    now_iso)
from engine.model import EngineError  # noqa: E402
from engine.parsing import parse_input as parse_midi  # noqa: E402

PROVIDER = "local-midi"
TIER = "A"
LICENSE = "本地购买·仅自用"
DEFAULT_ROOT = "/home/luo/dsh/midi/extracted"
DEFAULT_REPORT = "/home/luo/harp-tab-data/local-midi-ingest-report.json"
MIDI_SUFFIXES = (".mid", ".midi", ".rmi", ".kar")
CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")

# package name fragment -> genre (checked in order)
PACKAGE_GENRE_RULES = (
    ("10178", "游戏"),
    ("1096", "动漫"),
    ("113首", "电影"),
    ("116首", "英文"),
    ("117首", "爵士"),
    ("121首", "布鲁斯"),
    ("157首", "世界名曲"),
    ("163", "国歌"),
    ("1676", "吉他"),
    ("250首", "中文流行"),
    ("255首", "整曲"),
    ("3400", "古典"),
    ("500首", "综合"),
    ("76首", "日文"),
    ("8034", "铃声"),
    ("949", "欧美"),
    ("1572", "古典吉他"),
    ("经典吉他", "古典吉他"),
    ("MIDI音頻", "综合"),
)

ZIP_GENRE = {
    "儿童歌曲": "儿童",
    "国内流行": "中文流行",
    "港台歌曲": "港台流行",
    "日韩歌曲": "日韩",
    "欧美歌曲": "欧美",
    "爵士Jazz": "爵士",
    "蓝调音乐": "布鲁斯",
    "节奏模板": "节奏模板",
}

# third-level folders under MIDI音頻/<category>/ that are categories, not artists
NON_ARTIST_DIRS = {
    "综合", "男歌", "女歌", "杂", "其它", "其他", "其他音乐", "吉他音乐",
    "精品合集", "整曲Midi", "带歌词的歌曲", "片段MIDI", "2019最新流行",
    "港台男歌手", "awm_songs", "实达套装Midi", "多米尼克·史卡拉蒂作品集",
    "巴赫作品集", "Enya作品集", "Roxxette作品集", "12b", "unk",
}
ARTIST_CATEGORIES = {"港台歌曲", "国内流行", "日韩歌曲"}


@dataclass
class Candidate:
    path: str
    package: str
    rel: str
    sha1: str
    size: int
    title: str
    composer: str | None
    genre: str
    duration: float | None
    has_txt: bool
    cjk: bool
    valid: bool = True
    error: str | None = None

    def score(self) -> tuple:
        """Higher is better when collapsing the same sha1."""
        return (self.has_txt, self.cjk, bool(self.composer), -len(self.title))


@dataclass
class PackageStats:
    archive: str
    package: str
    genre: str
    midi_files: int = 0
    valid: int = 0
    invalid: int = 0
    duplicates: int = 0
    ingested: int = 0
    bytes: int = 0
    cjk_titles: int = 0
    txt_titles: int = 0
    errors: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        d = {k: v for k, v in self.__dict__.items() if k != "errors"}
        d["errors_sample"] = self.errors[:10]
        return d


def decode_text(raw: bytes) -> str:
    for enc in ("utf-8-sig", "gbk", "utf-8", "big5", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def parse_okplay(text: str) -> tuple[str | None, str | None]:
    """OKPLAY lyric TXT: after ``View=`` the first non-empty line is the song
    name, the second is ``演唱/作曲/编曲`` (ENKA/OKPLAY export)."""
    lines = [ln.strip().lstrip("\ufeff") for ln in text.splitlines()]
    idx = next((i for i, ln in enumerate(lines) if ln.lower().startswith("view=")), None)
    rest = [ln for ln in (lines[idx + 1:] if idx is not None else lines) if ln]
    rest = [ln for ln in rest if not ln.lower().startswith(("picture=", "view=", "langualer="))]
    if not rest:
        return None, None
    title = rest[0].strip()
    composer = None
    if len(rest) > 1:
        second = rest[1].strip()
        if "/" in second:
            composer = second.split("/")[0].strip() or None
        elif len(second) <= 40 and CJK_RE.search(second):
            composer = second
    return (title or None), (composer or None)


def clean_title(stem: str) -> str:
    title = stem.replace("_", " ").strip()
    title = re.sub(r"\s+", " ", title)
    return title or "未命名"


def parse_film_catalog(root: Path) -> dict[str, str]:
    """``113首电影音乐/目录.txt``: ``001 碟中碟1★★★★★`` -> {"001": "碟中碟1"}."""
    out: dict[str, str] = {}
    for catalog in root.glob("113首*/目录.txt"):
        text = decode_text(catalog.read_bytes())
        for line in text.splitlines():
            m = re.match(r"^\s*(\d{2,4})\s+(.+?)\s*$", line)
            if not m:
                continue
            title = re.sub(r"[★☆\s]+$", "", m.group(2)).strip()
            if title:
                out.setdefault(m.group(1), title)
    return out


def package_genre(parts: list[str]) -> str:
    pkg = parts[0]
    if pkg.startswith("MIDI音頻"):
        if len(parts) > 2:
            cat = parts[1]
            return ZIP_GENRE.get(cat, cat)
        return "综合"
    for needle, genre in PACKAGE_GENRE_RULES:
        if needle in pkg:
            return genre
    return pkg


def composer_from_path(parts: list[str]) -> str | None:
    """``MIDI音頻/港台歌曲/周杰伦/稻香.mid`` -> 周杰伦 (only real artist folders)."""
    if not parts or not parts[0].startswith("MIDI音頻") or len(parts) < 4:
        return None
    category, folder = parts[1], parts[2]
    if category not in ARTIST_CATEGORIES:
        return None
    if folder in NON_ARTIST_DIRS:
        return None
    return folder or None


def title_from_path(parts: list[str], stem: str, composer: str | None) -> str:
    title = clean_title(stem)
    if composer:
        for sep in ("_", "-", "－", "—"):
            if title.startswith(composer + sep):
                title = title[len(composer) + len(sep):].strip() or title
                break
    return title


def scan_one(args: tuple[str, str, str, dict[str, str]]) -> dict:
    """Worker: read + validate + hash one MIDI file (no BLOB is kept)."""
    path_s, root_s, film_key, film_map = args
    path = Path(path_s)
    try:
        data = path.read_bytes()
    except OSError as exc:
        return {"path": path_s, "valid": False, "error": f"read: {exc}"}
    rel = str(path.relative_to(root_s))
    parts = Path(rel).parts
    package = parts[0] if parts else ""
    genre = package_genre(list(parts))
    composer = None
    title = None
    has_txt = False
    txt = path.with_suffix(".TXT")
    if not txt.exists():
        txt = path.with_suffix(".txt")
    if txt.exists():
        try:
            has_txt = True
            title, composer = parse_okplay(decode_text(txt.read_bytes()))
        except OSError:
            has_txt = False
    if not title and film_key:
        title = film_map.get(film_key)
    composer = composer or composer_from_path(list(parts))
    if not title:
        title = title_from_path(list(parts), path.stem, composer)
    cjk = bool(CJK_RE.search(title or ""))
    duration = None
    valid = len(data) >= 14 and data[:4] == b"MThd"
    error = None
    if not valid:
        error = "缺少 MThd 头（不是标准 MIDI）"
    else:
        try:
            score = parse_midi(data, "midi")
            notes = [n for v in score.voices for n in v.notes if not n.is_rest]
            if not notes:
                valid, error = False, "[ERR_NO_VOICES] 无可转换音符"
            else:
                end = max(n.start + n.duration for n in notes)
                tempo = score.tempo or 90
                duration = round(end * 60.0 / tempo, 2)
        except EngineError as exc:
            valid, error = False, str(exc)[:200]
        except Exception as exc:  # noqa: BLE001 - report the real parser error
            valid = False
            error = f"{type(exc).__name__}: {str(exc)[:160]}"
    return {
        "path": path_s, "package": package, "rel": rel,
        "sha1": hashlib.sha1(data).hexdigest(), "size": len(data),
        "title": title, "composer": composer, "genre": genre,
        "duration": duration, "has_txt": has_txt, "cjk": cjk,
        "valid": valid, "error": error,
    }


def list_midi_files(root: Path) -> list[Path]:
    files = [p for p in root.rglob("*")
             if p.is_file() and p.suffix.lower() in MIDI_SUFFIXES]
    files.sort(key=lambda p: str(p))
    return files


def film_key_for(rel: str) -> str:
    """``113首电影音乐/001.mid`` -> ``001``."""
    parts = Path(rel).parts
    if parts and parts[0].startswith("113首") and len(parts) >= 2:
        return Path(parts[-1]).stem
    return ""


def scan_all(root: Path, *, jobs: int, limit: int | None, quiet: bool) -> list[dict]:
    files = list_midi_files(root)
    if limit:
        files = files[:limit]
    film_map = parse_film_catalog(root)
    tasks = [(str(p), str(root), film_key_for(str(p.relative_to(root))), film_map)
             for p in files]
    results: list[dict] = []
    t0 = time.time()
    progress = common.Progress("scan", total=len(tasks), every=1000, quiet=quiet)
    if jobs <= 1:
        for task in tasks:
            results.append(scan_one(task))
            progress.tick()
    else:
        with ProcessPoolExecutor(max_workers=jobs) as pool:
            for item in pool.map(scan_one, tasks, chunksize=16):
                results.append(item)
                progress.tick()
    progress.done()
    if not quiet:
        print(f"  扫描 {len(results)} 个文件，用时 {time.time() - t0:.1f}s", flush=True)
    return results


def build_candidates(results: list[dict], stats: dict[str, PackageStats],
                     *, quiet: bool) -> list[Candidate]:
    groups: dict[str, list[Candidate]] = {}
    for item in results:
        pkg = item.get("package") or ""
        st = stats.setdefault(pkg, PackageStats(
            archive=pkg, package=pkg, genre=item.get("genre") or ""))
        st.midi_files += 1
        if not item.get("valid"):
            st.invalid += 1
            if len(st.errors) < 50:
                st.errors.append(f"{item.get('rel')}: {item.get('error')}")
            continue
        st.valid += 1
        st.bytes += int(item.get("size") or 0)
        if item.get("cjk"):
            st.cjk_titles += 1
        if item.get("has_txt") and item.get("title"):
            st.txt_titles += 1
        cand = Candidate(
            path=item["path"], package=pkg, rel=item["rel"],
            sha1=item["sha1"], size=int(item["size"]),
            title=item["title"], composer=item.get("composer"),
            genre=item.get("genre") or "", duration=item.get("duration"),
            has_txt=bool(item.get("has_txt")), cjk=bool(item.get("cjk")))
        groups.setdefault(cand.sha1, []).append(cand)
    winners: list[Candidate] = []
    for digest, items in groups.items():
        items.sort(key=lambda c: c.score(), reverse=True)
        winner = items[0]
        if len(items) > 1:
            stats[winner.package].duplicates += len(items) - 1
            if not quiet:
                print(f"  去重 {digest[:12]}: 保留 {winner.rel}，丢弃 "
                      f"{[i.rel for i in items[1:]][:3]}", flush=True)
        winners.append(winner)
    winners.sort(key=lambda c: (c.package, c.rel))
    return winners


def report_payload(winners: list[Candidate], stats: dict[str, PackageStats],
                   results: list[dict], *, args, elapsed: float) -> dict:
    failures = [{"path": i["rel"], "package": i.get("package"),
                 "error": i.get("error")} for i in results if not i.get("valid")]
    by_pkg = [stats[k].as_dict() for k in sorted(stats)]
    return {
        "provider": PROVIDER,
        "root": str(args.root),
        "db": str(args.db),
        "dry_run": args.dry_run,
        "elapsed_s": round(elapsed, 1),
        "scanned": len(results),
        "valid": sum(1 for i in results if i.get("valid")),
        "invalid": len(failures),
        "unique_sha1": len(winners),
        "duplicates_removed": sum(1 for i in results if i.get("valid")) - len(winners),
        "would_ingest": len(winners),
        "bytes_unique": sum(c.size for c in winners),
        "cjk_titles": sum(1 for c in winners if c.cjk),
        "txt_titles": sum(1 for c in winners if c.has_txt),
        "by_package": by_pkg,
        "failures": failures[:500],
        "failures_total": len(failures),
    }


def ensure_schema(con) -> None:
    libdb.init_db(con)


def ingest(winners: list[Candidate], con, db_path: Path, *,
           batch: int, limit: int | None, quiet: bool,
           stats: dict[str, PackageStats]) -> dict:
    incoming = sum(c.size for c in (winners[:limit] if limit else winners))
    try:
        common.guard(con, db_path, int(incoming * 1.1) + 50 * 1024 ** 2)
    except libdb.StorageLimitError as exc:
        raise SystemExit(f"存储上限：{exc}")
    pending = 0
    inserted = 0
    updated = 0
    total_bytes = 0
    t0 = time.time()
    progress = common.Progress("insert", total=len(winners), every=max(1, batch // 2),
                               quiet=quiet)
    for idx, c in enumerate(winners):
        if limit and inserted >= limit:
            break
        data = Path(c.path).read_bytes()
        digest = hashlib.sha1(data).hexdigest()
        if digest != c.sha1:  # file changed under us; trust the bytes actually read
            c.sha1 = digest
        piece_id = f"{PROVIDER}:{digest[:16]}"
        existed = con.execute("SELECT 1 FROM pieces WHERE id=?", (piece_id,)).fetchone()
        piece = {
            "id": piece_id, "provider": PROVIDER, "tier": TIER,
            "title": c.title, "title_pinyin": None, "composer": c.composer,
            "genre": c.genre, "key": None, "meter": None,
            "duration": c.duration, "difficulty": None, "instruments": None,
            "license": LICENSE, "license_url": None, "source_url": None,
            "has_midi": 0, "has_mxl": 0, "popularity": 0.0,
            "fetched_at": now_iso(), "midi_sha1": digest, "midi_size": len(data),
        }
        insert_piece(con, piece)
        attach_file(con, piece_id, data)
        stats[c.package].ingested += 1
        inserted += 1
        if existed:
            updated += 1
        total_bytes += len(data)
        pending += 1
        progress.tick()
        if pending >= batch:
            con.commit()
            pending = 0
            try:
                common.guard(con, db_path, batch * 40000)
            except libdb.StorageLimitError as exc:
                print(f"!! 存储守卫：{exc}", file=sys.stderr)
                break
    con.commit()
    progress.done()
    return {"inserted": inserted, "updated": updated, "bytes": total_bytes,
            "elapsed_s": round(time.time() - t0, 1)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Ingest purchased local MIDI into library.db")
    ap.add_argument("--root", default=DEFAULT_ROOT, help="解压根目录（每包一个子目录）")
    ap.add_argument("--db", default=str(libdb.default_db_path()))
    ap.add_argument("--dry-run", action="store_true", help="只扫描/校验/去重，不写库")
    ap.add_argument("--limit", type=int, default=None, help="只处理前 N 个文件/入库 N 首")
    ap.add_argument("--jobs", type=int, default=max(1, min(3, (os.cpu_count() or 2) - 1)))
    ap.add_argument("--batch", type=int, default=400)
    ap.add_argument("--report", default=None, help="JSON 报告路径")
    ap.add_argument("--max-bytes", default=None, help="覆盖 LIBRARY_MAX_BYTES")
    ap.add_argument("--json", action="store_true", help="只输出最终 JSON")
    args = ap.parse_args(argv)
    args.root = Path(args.root)
    args.db = Path(args.db)
    if args.max_bytes:
        os.environ["LIBRARY_MAX_BYTES"] = str(args.max_bytes)
    if not args.root.exists():
        print(f"找不到解压目录：{args.root}", file=sys.stderr)
        return 2

    t0 = time.time()
    head = {"provider": PROVIDER, "tier": TIER, "license": LICENSE,
            "root": str(args.root), "db": str(args.db), "dry_run": args.dry_run}
    if not args.json:
        print(json.dumps(head, ensure_ascii=False), flush=True)

    results = scan_all(args.root, jobs=args.jobs, limit=args.limit, quiet=args.json)
    stats: dict[str, PackageStats] = {}
    winners = build_candidates(results, stats, quiet=args.json)
    summary = report_payload(winners, stats, results, args=args, elapsed=time.time() - t0)

    con = None
    if not args.dry_run:
        con = common.open_db(args.db)
        con.execute("PRAGMA busy_timeout=60000")
        ensure_schema(con)
        insert_stats = ingest(winners, con, args.db, batch=args.batch,
                              limit=args.limit, quiet=args.json, stats=stats)
        summary.update(insert_stats)
        # per-package counters were snapshotted before insert; refresh them
        summary["by_package"] = [stats[k].as_dict() for k in sorted(stats)]
        counts = {r["provider"]: r["n"] for r in con.execute(
            "SELECT provider, COUNT(*) AS n FROM pieces GROUP BY provider")}
        summary["by_provider"] = counts
        summary["db_bytes"] = libdb.db_bytes(con, args.db)
        summary["db_bytes_human"] = libdb.human_bytes(summary["db_bytes"])
        summary["pieces"] = con.execute("SELECT COUNT(*) FROM pieces").fetchone()[0]
        summary["files"] = con.execute("SELECT COUNT(*) FROM files").fetchone()[0]
        rows = con.execute("SELECT title FROM pieces WHERE provider=?",
                           (PROVIDER,)).fetchall()
        summary["local_midi_cjk"] = sum(1 for r in rows if CJK_RE.search(r[0] or ""))
        finish(con, provider=PROVIDER, stats=summary)
        con.close()
    else:
        summary["existing_local_midi"] = None

    if args.report:
        Path(args.report).parent.mkdir(parents=True, exist_ok=True)
        Path(args.report).write_text(
            json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        print("\n== 每包明细 ==")
        for pkg in sorted(stats):
            st = stats[pkg]
            print(f"  {pkg}: midi={st.midi_files} valid={st.valid} invalid={st.invalid} "
                  f"dup={st.duplicates} ingest={st.ingested} "
                  f"cjk={st.cjk_titles} txt={st.txt_titles} {st.bytes/1048576:.1f}MB")
        print(f"\n扫描 {summary['scanned']}，有效 {summary['valid']}，无效 {summary['invalid']}，"
              f"唯一 {summary['unique_sha1']}，去重 {summary['duplicates_removed']}，"
              f"中文标题 {summary['cjk_titles']}，TXT标题 {summary['txt_titles']}")
        if not args.dry_run:
            print(f"入库 {summary['inserted']} 首（更新 {summary['updated']}），"
                  f"{summary['bytes']/1048576:.1f}MB，"
                  f"库 {summary['db_bytes_human']}，provider={summary['by_provider']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
