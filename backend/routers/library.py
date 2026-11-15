"""``/api/library/*`` router (contracts.md §7.2).

Mounted by M4's ``backend/main.py``; this module never imports ``main`` so it can
be mounted on a bare FastAPI app in tests::

    app = FastAPI()
    install_error_handlers(app)
    app.include_router(router)
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
from urllib.parse import quote

from fastapi import APIRouter, Body, Query
from fastapi.responses import Response

from ..errors import ApiError
from ..library import db as libdb
from ..library.convert import convert_piece
from ..library.external import get_external, search_cards, search_external
from ..library.models import SCHEMA, PROVIDERS, piece_to_dict, providers
from ..library.search import get_files, get_piece, search

router = APIRouter(prefix="/api/library", tags=["library"])


@contextmanager
def _conn():
    con = libdb.connect()
    try:
        libdb.init_db(con)
        yield con
    finally:
        con.close()


def _provider_counts(con) -> dict:
    return {r["provider"]: r["n"] for r in con.execute(
        "SELECT provider, COUNT(*) AS n FROM pieces GROUP BY provider")}


def _storage(con) -> dict:
    path = libdb.default_db_path()
    try:
        return libdb.storage_stats(con, path)
    except Exception:  # pragma: no cover - stats must never break the API
        return {"pieces": 0, "db_bytes": 0, "max_bytes": libdb.max_bytes()}


@router.get("/providers")
def api_providers():
    with _conn() as con:
        return {
            "schema": SCHEMA,
            "mode": libdb.library_mode(),
            "providers": providers(counts=_provider_counts(con)),
        }


@router.get("/search")
def api_search(
        q: str = Query("", max_length=120),
        provider: str | None = Query(None, max_length=40),
        tier: str | None = Query(None, pattern="^[ABab]$"),
        genre: str | None = Query(None, max_length=60),
        key: str | None = Query(None, max_length=12),
        composer: str | None = Query(None, max_length=120),
        page: int = Query(1, ge=1),
        page_size: int = Query(20, ge=1, le=100)):
    with _conn() as con:
        body = search(con, q, provider=provider, tier=tier, genre=genre, key=key,
                      composer=composer, page=page, page_size=page_size)
        want_external = (tier or "").upper() != "A"
        external = search_external(con, q, provider=provider, limit=30) if want_external else []
        body["external_results"] = external
        body["external_total"] = len(external)
        body["search_cards"] = search_cards(q, limit=5) if want_external else []
        body["mode"] = libdb.library_mode()
        return body


@router.get("/pieces/{piece_id}")
def api_piece(piece_id: str):
    with _conn() as con:
        piece = get_piece(con, piece_id)
        if piece is None:
            link = get_external(con, piece_id)
            if link is None:
                raise ApiError("ERR_LIBRARY_NOT_FOUND", 404, "曲库中没有这首曲子",
                               detail=f"id={piece_id}", stage="library")
            return {"schema": SCHEMA, "piece": link, "files": []}
        files = get_files(con, piece_id)
        if not piece["convertible"] and not piece["page_url"]:
            row = con.execute("SELECT source_url FROM pieces WHERE id=?", (piece_id,)).fetchone()
            piece["page_url"] = row["source_url"] if row else None
        return {"schema": SCHEMA, "piece": piece, "files": files}


def _http_header(value: str) -> str:
    """HTTP headers are latin-1 only; percent-encode non-ASCII (e.g. 中文许可)."""
    value = str(value or "")
    try:
        value.encode("latin-1")
        return value
    except UnicodeEncodeError:
        return quote(value, safe="")


@router.get("/pieces/{piece_id}/file")
def api_file(piece_id: str):
    """A-tier only. B-tier ids (or B rows) get ``403 ERR_LIBRARY_TIER``."""
    with _conn() as con:
        row = con.execute("SELECT * FROM pieces WHERE id = ?", (piece_id,)).fetchone()
        if row is None:
            if get_external(con, piece_id) is not None:
                raise ApiError(
                    "ERR_LIBRARY_TIER", 403,
                    "该曲目来自外站，本站不代理下载；请点击「去原站」下载后拖回来",
                    detail=f"id={piece_id}", stage="library")
            raise ApiError("ERR_LIBRARY_NOT_FOUND", 404, "曲库中没有这首曲子",
                           detail=f"id={piece_id}", stage="library")
        piece = piece_to_dict(row)
        if piece["tier"] != "A":
            raise ApiError("ERR_LIBRARY_TIER", 403,
                           "该曲目来自外站，本站不代理下载", detail=f"id={piece_id}",
                           stage="library")
        if not piece["has_midi"]:
            raise ApiError("ERR_LIBRARY_NOT_FOUND", 404, "这首曲子还没有 MIDI 文件",
                           detail=f"id={piece_id}", stage="library")
        blob = con.execute(
            "SELECT data FROM files WHERE piece_id=? AND format='midi'",
            (piece_id,)).fetchone()
        if blob is None or blob["data"] is None:
            raise ApiError("ERR_LIBRARY_NOT_FOUND", 404, "这首曲子还没有 MIDI 文件",
                           detail=f"id={piece_id}", stage="library")
        data = bytes(blob["data"])
        name = (piece["title"] or "piece").replace('"', "").replace("/", "_")[:80]
        return Response(
            content=data, media_type="audio/midi",
            headers={
                "Content-Disposition":
                    f"attachment; filename*=UTF-8''{quote(name)}.mid",
                "X-Library-Tier": "A",
                "X-Library-License": _http_header(piece["license"] or ""),
                "X-Library-Source": _http_header(
                    piece["source_url"] or PROVIDERS.get(
                        piece["provider"] or "", PROVIDERS["pdmx"]).homepage),
                "Cache-Control": "public, max-age=86400",
            })


@router.post("/pieces/{piece_id}/convert")
def api_convert(piece_id: str, payload: dict | None = Body(default=None)):
    """A-tier: load the stored MIDI and run the shared conversion pipeline."""
    raw = payload or {}
    options = raw.get("options", raw) if isinstance(raw, dict) else {}
    with _conn() as con:
        return convert_piece(con, piece_id, options)


@router.get("/attribution")
def api_attribution():
    with _conn() as con:
        storage = _storage(con)
        items = []
        for pid, p in PROVIDERS.items():
            n = con.execute("SELECT COUNT(*) FROM pieces WHERE provider=?", (pid,)).fetchone()[0]
            if n == 0 and p.tier == "A":
                continue
            items.append({
                "id": pid, "name": p.name, "tier": p.tier, "license": p.license,
                "attribution": p.attribution, "homepage": p.homepage,
                "pieces": n,
            })
        return {
            "schema": SCHEMA,
            "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
            "providers": items,
            "storage": storage,
            "notice": "A 级曲目按原许可再分发；B 级仅提供链接，文件版权归原站/原作者。",
        }


__all__ = ["router"]
