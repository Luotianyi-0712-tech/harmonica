#!/usr/bin/env python
"""Seed a curated Chinese-pop B-tier catalogue (link-only, no file hosting).

Why: PDMX has 0 CJK titles and 0 Chinese pop; the A-tier licence cannot host
copyrighted Chinese songs. This catalogue gives the search box real Chinese
titles/composers and opens the origin site (MuseScore search) where the user can
download a score and drag it back into the importer.

Usage:
    python scripts/library/seed_cn_catalog.py --db /home/luo/harp-tab-data/library.db
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from backend.library.db import connect, init_db  # noqa: E402

WUBAI = [
    "突然的自我", "挪威的森林", "浪人情歌", "爱情的尽头", "你是我的花朵",
    "白鸽", "世界第一等", "坚强的理由", "被动", "牵挂", "痛哭的人", "晚风",
    "孤星泪", "如果这都不算爱", "你是我的唯一", "夏夜晚风", "树枝孤鸟",
    "冲冲冲", "煞到你", "爱情限时批", "一生最爱的人", "无声的所在",
    "心爱的再会啦", "返去故乡", "点烟", "美丽新世界",
]
LUOTIANYI = [
    "权御天下", "达拉崩吧", "普通disco", "九九八十一", "万神纪", "大氿歌",
    "牵丝戏", "霜雪千年", "白石溪", "千年食谱颂", "追光使者", "星愿",
    "一半一半", "天行健", "天将降大任", "繁华唱遍", "八辈子", "天朝文科生",
    "天朝理科生", "神的随波逐流", "极乐净土", "前前前世", "病名为爱",
    "岁月成碑", "镜花水月", "落花情", "梦回还", "狐言", "逆浪千秋", "江山雪",
    "天策枪魂", "霜雪千年（古筝版）",
]
OTHER = [
    ("周杰伦", ["稻香", "晴天", "告白气球", "青花瓷", "夜曲", "简单爱",
               "东风破", "菊花台", "七里香", "千里之外", "听妈妈的话",
               "双截棍", "龙卷风", "星晴", "可爱女人", "上海一九四三"]),
    ("林俊杰", ["江南", "曹操", "修炼爱情", "可惜没如果", "她说", "一千年以后"]),
    ("邓紫棋", ["泡沫", "句号", "光年之外"]),
    ("陈奕迅", ["十年", "浮夸", "富士山下", "好久不见"]),
    ("五月天", ["温柔", "突然好想你", "倔强"]),
    ("薛之谦", ["演员", "丑八怪", "认真的雪"]),
    ("李荣浩", ["模特", "李白", "老街"]),
    ("毛不易", ["消愁", "像我这样的人"]),
    ("王菲", ["红豆", "传奇", "匆匆那年"]),
    ("张学友", ["吻别", "一千个伤心的理由"]),
    ("刘德华", ["忘情水"]),
    ("周华健", ["朋友", "花心"]),
    ("任贤齐", ["心太软"]),
    ("张信哲", ["爱如潮水"]),
    ("孙燕姿", ["遇见", "天黑黑"]),
    ("蔡依林", ["倒带", "舞娘"]),
    ("梁静茹", ["勇气", "宁夏"]),
    ("田馥甄", ["小幸运"]),
    ("周深", ["大鱼", "起风了"]),
    ("赵雷", ["成都"]),
    ("朴树", ["平凡之路"]),
    ("李健", ["贝加尔湖畔"]),
    ("宋冬野", ["董小姐"]),
    ("陈粒", ["奇妙能力歌"]),
]
OTHER_SIMPLE = ["起风了", "芒种", "赤伶", "月亮代表我的心", "童话", "后来",
                "光年之外", "大鱼", "小幸运", "成都", "平凡之路", "贝加尔湖畔",
                "董小姐", "奇妙能力歌", "茉莉花", "梁祝", "春节序曲", "二泉映月",
                "赛马", "彩云追月", "金蛇狂舞", "送别", "康定情歌"]


def slug(text: str) -> str:
    import hashlib
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]


def row(title: str, composer: str) -> dict:
    q = f"{composer} {title}".strip()
    return {
        "id": f"ext:cn:{slug(q)}",
        "title": title,
        "composer": composer,
        "source": "musescore",
        "page_url": f"https://musescore.com/sheetmusic?text={quote(q)}",
        "file_url": None,
        "license_note": "MuseScore 原站搜索/下载；本站不缓存；部分曲目需登录/Pro",
        "query_url": f"https://www.ccguitar.cn/search.php?keyword={quote(q)}",
        "tier": "B",
    }


def build_rows() -> list[dict]:
    rows = [row(t, "伍佰") for t in WUBAI]
    rows += [row(t, "洛天依") for t in LUOTIANYI]
    for composer, titles in OTHER:
        rows += [row(t, composer) for t in titles]
    rows += [row(t, "中文流行") for t in OTHER_SIMPLE]
    # de-duplicate by id/title+composer
    seen, out = set(), []
    for r in rows:
        key = (r["title"], r["composer"])
        if key in seen:
            continue
        seen.add(key)
        out.append(r)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="/home/luo/harp-tab-data/library.db")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    rows = build_rows()
    print(f"rows={len(rows)}")
    if args.dry_run:
        for r in rows[:5]:
            print(r)
        return 0
    con = connect(args.db)
    init_db(con)
    sql = """INSERT OR REPLACE INTO external_links
             (id,title,composer,source,page_url,file_url,license_note,query_url,tier)
             VALUES (:id,:title,:composer,:source,:page_url,:file_url,
                     :license_note,:query_url,:tier)"""
    con.executemany(sql, rows)
    con.commit()
    n = con.execute("SELECT COUNT(*) FROM external_links").fetchone()[0]
    print(f"external_links total={n}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
