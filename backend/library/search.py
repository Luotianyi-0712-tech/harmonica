"""Search / detail / pagination over the local library (contracts.md §7.2)."""
from __future__ import annotations

import re
import sqlite3

from .db import SCHEMA_VERSION
from .aliases import query_variants, suggestions as alias_suggestions
from .models import PIECE_FIELDS, piece_to_dict

_CJK = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]")
_TOKEN = re.compile(r"[^\s]+")


def _fts_query(q: str) -> str:
    """Turn a user string into a safe FTS5 MATCH expression.

    ASCII words get a prefix ``*`` (so "bach" matches "BachJS"), CJK words are
    quoted as whole tokens; FTS5 operators are stripped instead of passed on.
    """
    tokens: list[str] = []
    for raw in _TOKEN.findall(q or ""):
        tok = raw.replace('"', " ").replace("*", " ").replace(":", " ").strip()
        if not tok:
            continue
        tok = tok.replace("-", " ")
        for part in tok.split():
            if re.search(r"[A-Za-z0-9]", part):
                tokens.append(f'"{part}"*')
            else:
                tokens.append(f'"{part}"')
    return " AND ".join(tokens)


def clamp_page(page: int | None, page_size: int | None) -> tuple[int, int]:
    try:
        page = int(page or 1)
    except (TypeError, ValueError):
        page = 1
    try:
        page_size = int(page_size or 20)
    except (TypeError, ValueError):
        page_size = 20
    page = max(1, page)
    page_size = max(1, min(100, page_size))
    return page, page_size


def _filters(provider: str | None, tier: str | None, genre: str | None,
             key: str | None, composer: str | None) -> tuple[str, list]:
    clauses: list[str] = []
    args: list = []
    if provider:
        clauses.append("p.provider = ?")
        args.append(provider)
    if tier:
        clauses.append("p.tier = ?")
        args.append(tier.upper())
    if genre:
        clauses.append("(p.genre = ? OR p.genre LIKE ?)")
        args.extend([genre, f"%{genre}%"])
    if key:
        clauses.append("p.key = ?")
        args.append(key)
    if composer:
        clauses.append("(p.composer LIKE ? OR p.composer LIKE ?)")
        args.extend([f"%{composer}%", f"{composer}%"])
    return (" AND ".join(clauses), args)


def _like_search(con: sqlite3.Connection, q: str, where: str, args: list,
                 limit: int, offset: int) -> tuple[int, list]:
    like = f"%{q}%"
    cond = "(p.title LIKE ? OR p.composer LIKE ? OR p.title_pinyin LIKE ?)"
    base = f"FROM pieces p WHERE {cond}" + (f" AND {where}" if where else "")
    full_args = [like, like, like] + args
    total = con.execute(f"SELECT COUNT(*) {base}", full_args).fetchone()[0]
    rows = con.execute(
        f"SELECT p.* {base} ORDER BY p.popularity DESC, p.title COLLATE NOCASE "
        f"LIMIT ? OFFSET ?", full_args + [limit, offset]).fetchall()
    return total, rows


def _search_impl(con: sqlite3.Connection, q: str = "", *,
           provider: str | None = None, tier: str | None = None,
           genre: str | None = None, key: str | None = None,
           composer: str | None = None,
           page: int = 1, page_size: int = 20) -> dict:
    """Search the A-tier catalogue. Empty ``q`` lists popular/bundled items."""
    page, page_size = clamp_page(page, page_size)
    offset = (page - 1) * page_size
    q = (q or "").strip()
    where, args = _filters(provider, tier, genre, key, composer)
    rows: list = []
    total = 0

    if q:
        expr = _fts_query(q)
        fts_ok = bool(expr)
        if fts_ok:
            try:
                base = ("FROM pieces_fts f JOIN pieces p ON p.rowid = f.rowid "
                        "WHERE f MATCH ?" + (f" AND {where}" if where else ""))
                full_args = [expr] + args
                total = con.execute(f"SELECT COUNT(*) {base}", full_args).fetchone()[0]
                rows = con.execute(
                    f"SELECT p.* {base} ORDER BY bm25(pieces_fts), p.popularity DESC, "
                    f"p.title COLLATE NOCASE LIMIT ? OFFSET ?",
                    full_args + [page_size, offset]).fetchall()
            except sqlite3.OperationalError:
                rows, total = [], 0
        if total == 0:
            # CJK has no FTS5 word breaks; LIKE is also the safety net for
            # partial/prefix misses and queries that strip to nothing.
            # (Only when there are no hits at all — a deep page must not
            # silently switch query mode and change `total`.)
            total, rows = _like_search(con, q, where, args, page_size, offset)
    else:
        base = "FROM pieces p" + (f" WHERE {where}" if where else "")
        total = con.execute(f"SELECT COUNT(*) {base}", args).fetchone()[0]
        rows = con.execute(
            f"SELECT p.* {base} ORDER BY p.popularity DESC, p.title COLLATE NOCASE "
            f"LIMIT ? OFFSET ?", args + [page_size, offset]).fetchall()

    results = [piece_to_dict(r) for r in rows]
    return {
        "schema": SCHEMA_VERSION,
        "query": q,
        "total": total,
        "page": page,
        "page_size": page_size,
        "results": results,
    }


def get_piece(con: sqlite3.Connection, piece_id: str):
    row = con.execute("SELECT * FROM pieces WHERE id = ?", (piece_id,)).fetchone()
    return piece_to_dict(row) if row else None


def get_files(con: sqlite3.Connection, piece_id: str) -> list[dict]:
    rows = con.execute(
        "SELECT format, size, sha1 FROM files WHERE piece_id = ? ORDER BY format",
        (piece_id,)).fetchall()
    return [dict(r) for r in rows]


def get_midi(con: sqlite3.Connection, piece_id: str):
    """Return ``(bytes, piece_row)`` for an A-tier piece, or ``(None, piece)``."""
    piece = con.execute("SELECT * FROM pieces WHERE id = ?", (piece_id,)).fetchone()
    if piece is None:
        return None, None
    row = con.execute(
        "SELECT data FROM files WHERE piece_id = ? AND format = 'midi'",
        (piece_id,)).fetchone()
    if row is None or row["data"] is None:
        return None, piece
    return bytes(row["data"]), piece


def popular(con: sqlite3.Connection, limit: int = 8) -> list[dict]:
    rows = con.execute(
        "SELECT * FROM pieces ORDER BY popularity DESC, id LIMIT ?",
        (max(1, int(limit)),)).fetchall()
    return [piece_to_dict(r) for r in rows]


def search(con: sqlite3.Connection, q: str = "", *,
           provider: str | None = None, tier: str | None = None,
           genre: str | None = None, key: str | None = None,
           composer: str | None = None,
           page: int = 1, page_size: int = 20) -> dict:
    """Search with Chinese/English/pinyin alias resolution.

    The first query variant with hits wins; the response records the original
    query, the matched alias and human suggestions. This is what makes
    ``小星星`` find ``Twinkle Twinkle Little Star`` and ``贝多芬`` find
    ``Beethoven`` without translating the 222k-row catalogue.
    """
    raw = (q or "").strip()
    if not raw:
        return _search_impl(con, q, provider=provider, tier=tier, genre=genre,
                            key=key, composer=composer, page=page,
                            page_size=page_size)
    tried: list[str] = []
    for variant in query_variants(raw):
        tried.append(variant)
        body = _search_impl(con, variant, provider=provider, tier=tier,
                            genre=genre, key=key, composer=composer,
                            page=page, page_size=page_size)
        if body["total"] > 0:
            body["query"] = raw
            body["matched_query"] = variant
            body["tried_queries"] = tried
            body["suggestions"] = alias_suggestions(raw)
            return body
    body = _search_impl(con, raw, provider=provider, tier=tier, genre=genre,
                        key=key, composer=composer, page=page,
                        page_size=page_size)
    body["query"] = raw
    body["matched_query"] = None
    body["tried_queries"] = tried
    body["suggestions"] = alias_suggestions(raw)
    return body


__all__ = ["search", "get_piece", "get_files", "get_midi", "popular", "clamp_page",
           "PIECE_FIELDS"]
