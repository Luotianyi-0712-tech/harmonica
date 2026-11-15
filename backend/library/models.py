"""Library data shapes and the provider registry (contracts.md §7)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

SCHEMA = "harp-library/v1"
PIECE_FIELDS = (
    "id", "provider", "tier", "title", "title_pinyin", "composer", "genre",
    "key", "meter", "duration", "difficulty", "instruments", "license",
    "license_url", "source_url", "has_midi", "has_mxl", "popularity",
    "fetched_at", "midi_sha1", "midi_size",
)


@dataclass(frozen=True)
class Provider:
    id: str
    name: str
    tier: str                    # "A" = 站内可下载/转换, "B" = 仅外链
    license: str
    attribution: str
    homepage: str
    note: str = ""
    search_url: str | None = None   # "{q}" placeholder


PROVIDERS: dict[str, Provider] = {
    "pdmx": Provider(
        id="pdmx", name="PDMX", tier="A", license="CC BY 4.0",
        attribution="PDMX (Long et al., 2024) · 原始条目来自 MuseScore 公版元数据",
        homepage="https://zenodo.org/records/15571083",
        note="25 万首公版 MusicXML 派生 MIDI；仅收录 license_conflict=false 的子集",
    ),
    "mutopia": Provider(
        id="mutopia", name="Mutopia Project", tier="A",
        license="CC BY / CC BY-SA / Public Domain（逐曲）",
        attribution="Mutopia Project · 制谱者与作曲家见曲目详情",
        homepage="https://www.mutopiaproject.org/",
        note="2,124 首古典/民歌/圣诗；LilyPond 生成、量化多轨",
    ),
    "open_hymnal": Provider(
        id="open_hymnal", name="Open Hymnal Project", tier="A",
        license="Public Domain", attribution="The Open Hymnal Project",
        homepage="http://openhymnal.org/",
        note="约 300 首公版圣诗，随包离线可用",
    ),
    "local-midi": Provider(
        id="local-midi", name="本地购买 MIDI", tier="A",
        license="本地购买·仅自用",
        attribution="用户购买的 MIDI 合集 · 仅本站自用，不对外分发",
        homepage="",
        note="约 4 万首本地购买的 MIDI（中文流行/港台/游戏/铃声/古典等），离线入库",
    ),
    "pop909": Provider(
        id="pop909", name="POP909", tier="A",
        license="MIT（代码仓库许可；数据集用于研究）",
        attribution="POP909: A Pop-song Dataset for Music Arrangement Generation (ISMIR 2020)",
        homepage="https://github.com/qingweisong/POP909-Dataset",
        note="909 首中文流行歌，含 MELODY/BRIDGE/PIANO 轨与歌名/歌手元数据；GitHub 直接下载",
    ),
    "musescore": Provider(
        id="musescore", name="MuseScore.com", tier="B",
        license="按曲目（用户上传）", attribution="MuseScore.com",
        homepage="https://musescore.com/",
        note="只给原站搜索/页面链接，本站不抓取、不代下载",
        search_url="https://musescore.com/sheetmusic?text={q}",
    ),
    "imslp": Provider(
        id="imslp", name="IMSLP / Petrucci Music Library", tier="B",
        license="逐文件按辖区判定", attribution="IMSLP",
        homepage="https://imslp.org/",
        note="89 万份谱，多为扫描件；本站只做元数据链接",
        search_url="https://imslp.org/index.php?title=Special:Search&search={q}",
    ),
    "bitmidi": Provider(
        id="bitmidi", name="BitMidi", tier="B",
        license="版权不明（民间转录）", attribution="BitMidi",
        homepage="https://bitmidi.com/",
        note="11 万首流行/游戏 MIDI；只链接，不缓存",
        search_url="https://bitmidi.com/search?q={q}",
    ),
    "ccguitar": Provider(
        id="ccguitar", name="虫虫钢琴", tier="B",
        license="按曲目/站点条款",
        attribution="虫虫钢琴 · 中文流行钢琴谱",
        homepage="https://www.ccguitar.cn/",
        note="中文流行钢琴谱；部分需登录/VIP，只做原站搜索跳转",
        search_url="https://www.ccguitar.cn/search.php?keyword={q}",
    ),
    "bilibili": Provider(
        id="bilibili", name="Bilibili", tier="B",
        license="按视频/专栏",
        attribution="Bilibili · 简谱/演奏搜索",
        homepage="https://search.bilibili.com/",
        note="视频/专栏里找简谱与演奏；只做搜索跳转",
        search_url="https://search.bilibili.com/all?keyword={q}%20简谱",
    ),
    "cpdl": Provider(
        id="cpdl", name="CPDL / ChoralWiki", tier="B",
        license="CPDL/GPL 式（逐曲）", attribution="Choral Public Domain Library",
        homepage="https://www.cpdl.org/",
        note="约 2.8 万份合唱谱；站点有 Cloudflare，仅链接",
        search_url="https://www.cpdl.org/wiki/index.php?search={q}&title=Special%3ASearch&fulltext=1",
    ),
}


def provider_info(provider_id: str, *, counts: dict | None = None) -> dict:
    p = PROVIDERS[provider_id]
    out: dict[str, Any] = {
        "id": p.id, "name": p.name, "tier": p.tier, "license": p.license,
        "attribution": p.attribution, "homepage": p.homepage, "note": p.note,
        "search_url": p.search_url,
        "convertible": p.tier == "A",
    }
    if counts is not None:
        out["pieces"] = int(counts.get(p.id, 0))
    return out


def providers(*, counts: dict | None = None) -> list[dict]:
    order = ["pdmx", "local-midi", "pop909", "mutopia", "open_hymnal",
             "musescore", "imslp", "bitmidi", "cpdl"]
    return [provider_info(pid, counts=counts) for pid in order]


def quota_id(provider: str, raw: str) -> str:
    return f"{provider}:{raw}"


def file_url(piece_id: str) -> str:
    return f"/api/library/pieces/{quote(piece_id, safe=':')}/file"


def piece_to_dict(row, *, has_file: bool | None = None) -> dict:
    """Row (sqlite3.Row/dict) -> contract §7.2 search/detail item."""
    d = dict(row)
    tier = d.get("tier") or "A"
    has_midi = bool(d.get("has_midi"))
    if has_file is not None:
        has_midi = has_file
    convertible = tier == "A" and has_midi
    return {
        "id": d.get("id"),
        "tier": tier,
        "provider": d.get("provider"),
        "title": d.get("title") or "(无标题)",
        "composer": d.get("composer"),
        "genre": d.get("genre"),
        "key": d.get("key"),
        "meter": d.get("meter"),
        "duration": d.get("duration"),
        "difficulty": d.get("difficulty"),
        "instruments": d.get("instruments"),
        "license": d.get("license"),
        "license_url": d.get("license_url"),
        "source_url": d.get("source_url"),
        "has_midi": has_midi,
        "has_mxl": bool(d.get("has_mxl")),
        "popularity": d.get("popularity") or 0.0,
        "midi_size": d.get("midi_size"),
        "midi_sha1": d.get("midi_sha1"),
        "convertible": convertible,
        "download_url": file_url(d["id"]) if convertible else None,
        "page_url": None if convertible else d.get("source_url"),
    }


def external_to_dict(row, *, query: str = "") -> dict:
    d = dict(row)
    search_url = d.get("query_url")
    if not search_url and query:
        tmpl = PROVIDERS.get(d.get("source") or "", Provider("", "", "B", "", "", "")).search_url
        search_url = tmpl.replace("{q}", quote(query)) if tmpl else None
    return {
        "id": d.get("id"),
        "tier": d.get("tier") or "B",
        "provider": d.get("source"),
        "title": d.get("title"),
        "composer": d.get("composer"),
        "genre": d.get("genre") or ("华语流行" if d.get("source") == "musescore" else None),
        "license_note": d.get("license_note"),
        "convertible": False,
        "download_url": None,
        "file_url": d.get("file_url"),
        "page_url": d.get("page_url"),
        "search_url": search_url,
    }
