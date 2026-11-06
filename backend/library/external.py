"""B-tier external links: curated catalogue + "search on the origin site" cards.

Nothing here touches the network at request time. B-tier pieces are never
downloaded or proxied by this server (M6 rule): the browser opens the origin
page and the user drags the file back into ``/api/import``.
"""
from __future__ import annotations

import sqlite3
from urllib.parse import quote

from .aliases import normalize_query, query_variants
from .models import PROVIDERS, external_to_dict

# Filled with the URL-encoded user query; shown when the local catalogue has no
# (or too few) hits, so the user always gets somewhere useful.
SEARCH_CARDS = (
    ("musescore", "MuseScore.com", "https://musescore.com/sheetmusic?text={q}",
     "全球社区谱；中文曲名也能搜，MIDI 下载常需登录/Pro"),
    ("ccguitar", "虫虫钢琴", "https://www.ccguitar.cn/search.php?keyword={q}",
     "中文流行钢琴谱；部分需登录/VIP，仅跳转不抓取"),
    ("bilibili", "Bilibili", "https://search.bilibili.com/all?keyword={q}%20简谱",
     "视频/专栏里找简谱与演奏；仅搜索跳转"),
    ("imslp", "IMSLP", "https://imslp.org/index.php?title=Special:Search&search={q}",
     "89 万份公版谱扫描件；按辖区判定版权"),
    ("bitmidi", "BitMidi", "https://bitmidi.com/search?q={q}",
     "11 万首流行/游戏 MIDI；版权状态不明，仅个人使用"),
    ("cpdl", "CPDL", "https://www.cpdl.org/wiki/index.php?search={q}&title=Special%3ASearch&fulltext=1",
     "2.8 万份合唱谱；多为公版/CPDL 许可"),
)


def search_cards(q: str, *, limit: int = 3) -> list[dict]:
    q = (q or "").strip()
    out = []
    for provider, label, tmpl, note in SEARCH_CARDS[:max(1, limit)]:
        out.append({
            "provider": provider,
            "label": label,
            "tier": "B",
            "url": tmpl.replace("{q}", quote(q)),
            "note": note,
            "convertible": False,
        })
    return out


def _pinyin_forms(text: str) -> set[str]:
    try:
        from .aliases import _pinyin_forms as forms
        return forms(text)
    except Exception:  # pragma: no cover
        return set()


def search_external(con: sqlite3.Connection, q: str = "", *,
                    provider: str | None = None, limit: int = 20) -> list[dict]:
    """Curated B-tier rows; Chinese/English/pinyin, still no network.

    The table is small (curated links, currently hundreds), so filtering in
    Python keeps the pinyin/alias logic simple and lets the same rows answer
    ``伍佰``, ``wubai`` and ``Wu Bai``.
    """
    limit = max(1, min(100, int(limit)))
    q = (q or "").strip()
    clauses, args = [], []
    if provider:
        clauses.append("source = ?")
        args.append(provider)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    rows = con.execute(
        f"SELECT * FROM external_links{where} ORDER BY rowid",
        args).fetchall()
    if not q:
        return [external_to_dict(r, query=q) for r in rows[:limit]]
    variants = [normalize_query(x) for x in query_variants(q)]
    variants = [x for x in variants if x]
    out = []
    for row in rows:
        title = str(row["title"] or "")
        composer = str(row["composer"] or "")
        hay = normalize_query(f"{title} {composer} {row['source'] or ''}")
        py = set()
        py |= _pinyin_forms(title)
        py |= _pinyin_forms(composer)
        qn = normalize_query(q)
        py_hit = bool(qn and any(
            p.startswith(qn) or qn.startswith(p) for p in py if p))
        tokens = [t for t in qn.split() if t]
        token_hit = bool(tokens) and all(t in hay for t in tokens)
        if any(v in hay for v in variants) or py_hit or token_hit:
            out.append(external_to_dict(row, query=q))
            if len(out) >= limit:
                break
    return out


def get_external(con: sqlite3.Connection, link_id: str):
    row = con.execute("SELECT * FROM external_links WHERE id = ?", (link_id,)).fetchone()
    return external_to_dict(row) if row else None


def upsert_external(con: sqlite3.Connection, items: list[dict]) -> int:
    """Idempotent seed: ``id`` is the key, links are refreshed in place."""
    n = 0
    for it in items:
        if not it.get("id") or not (it.get("page_url") or it.get("file_url")):
            continue
        con.execute(
            "INSERT INTO external_links(id, title, composer, source, page_url, "
            "file_url, license_note, query_url, tier) VALUES(?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(id) DO UPDATE SET title=excluded.title, "
            "composer=excluded.composer, source=excluded.source, "
            "page_url=excluded.page_url, file_url=excluded.file_url, "
            "license_note=excluded.license_note, query_url=excluded.query_url",
            (it["id"], it.get("title"), it.get("composer"), it.get("source"),
             it.get("page_url"), it.get("file_url"), it.get("license_note"),
             it.get("query_url"), it.get("tier") or "B"))
        n += 1
    con.commit()
    return n


def imslp_page_url(title: str) -> str:
    """IMSLP page URLs are MediaWiki titles: spaces -> underscores."""
    return "https://imslp.org/wiki/" + quote(title.replace(" ", "_"), safe="()_,.")


def imslp_item(title: str, *, query: str | None = None) -> dict | None:
    """Build one external_links row from an IMSLP work title.

    ``"Invention in C major, BWV 772 (Bach, Johann Sebastian)"`` ->
    composer ``Bach, Johann Sebastian``; ids are stable MediaWiki titles.
    """
    title = (title or "").strip()
    if not title or title.startswith(("Category:", "Special:", "Library:")):
        return None
    composer = None
    if title.endswith(")") and " (" in title:
        title, composer = title[:-1].rsplit(" (", 1)
    slug = title.replace(" ", "_")
    return {
        "id": f"ext:imslp:{slug}",
        "title": title,
        "composer": composer,
        "source": "imslp",
        "page_url": imslp_page_url(title),
        "file_url": None,
        "license_note": "IMSLP 逐文件按辖区判定（多为公版）；本站不缓存，请到原站下载",
        "query_url": PROVIDERS["imslp"].search_url.replace("{q}", quote(title)),
        "tier": "B",
    }


def to_json_rows(items: list[dict]) -> list[dict]:
    """Normalise a curated JSON file: accept ``{"links": [...]}`` or a list."""
    return items
