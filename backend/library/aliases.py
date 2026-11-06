"""Chinese/English/pinyin query resolution for the library search.

The PDMX catalogue is entirely English (0 CJK titles, 0 pinyin), so a raw
Chinese query can never match it. This module supplies the missing bridge:

* curate bilingual title/composer aliases for common classical/pop pieces;
* normalize traditional -> simplified, full-width, punctuation and type words;
* map pinyin (full or initials) back to the Chinese alias;
* expose a small list of query variants that the A-tier search can try.

It is deliberately data-only: no network, no DB, no FastAPI.
"""
from __future__ import annotations

import re
import unicodedata

try:  # optional at runtime; requirements.txt pins them for deployment
    from opencc import OpenCC
    _T2S = OpenCC("t2s")
except Exception:  # pragma: no cover
    _T2S = None

try:
    from pypinyin import Style, lazy_pinyin
except Exception:  # pragma: no cover
    lazy_pinyin = None
    Style = None

# Chinese title -> English search terms that actually exist in PDMX.
# Keep values short and distinctive; the A search is OR over these terms.
TITLE_ALIASES: dict[str, list[str]] = {
    "小星星": ["Twinkle Twinkle Little Star", "Twinkle"],
    "一闪一闪亮晶晶": ["Twinkle Twinkle Little Star", "Twinkle"],
    "致爱丽丝": ["Für Elise", "Fur Elise", "Elise"],
    "献给爱丽丝": ["Für Elise", "Fur Elise", "Elise"],
    "卡农": ["Canon in D", "Canon"],
    "天空之城": ["Castle in the Sky", "Laputa"],
    "生日快乐": ["Happy Birthday"],
    "欢乐颂": ["Ode to Joy"],
    "茉莉花": ["Jasmine Flower", "Molihua"],
    "月亮代表我的心": ["Moon Represents My Heart", "Teresa Teng"],
    "童话": ["Fairy Tale", "Michael Wong"],
    "小幸运": ["A Little Happiness", "Hebe Tien"],
    "匆匆那年": ["Fleet of Time"],
    "光年之外": ["Light Years Away"],
    "稻香": ["Rice Field", "Jay Chou"],
    "晴天": ["Sunny Day", "Jay Chou"],
    "告白气球": ["Love Confession", "Jay Chou"],
    "青花瓷": ["Blue and White Porcelain", "Jay Chou"],
    "夜曲": ["Nocturne", "Jay Chou"],
    "简单爱": ["Simple Love", "Jay Chou"],
    "东风破": ["East Wind Breaks", "Jay Chou"],
    "菊花台": ["Chrysanthemum Terrace", "Jay Chou"],
    "七里香": ["Common Jasmine Orange", "Jay Chou"],
    "千里之外": ["Far Away", "Jay Chou"],
    "听妈妈的话": ["Listen to Mother", "Jay Chou"],
    "双截棍": ["Nunchucks", "Jay Chou"],
    "龙卷风": ["Tornado", "Jay Chou"],
    "星晴": ["Starry Mood", "Jay Chou"],
    "可爱女人": ["Cute Woman", "Jay Chou"],
    "上海一九四三": ["Shanghai 1943", "Jay Chou"],
    "江南": ["Jiang Nan", "JJ Lin"],
    "曹操": ["Cao Cao", "JJ Lin"],
    "修炼爱情": ["Practice Love", "JJ Lin"],
    "可惜没如果": ["If Only", "JJ Lin"],
    "她说": ["She Says", "JJ Lin"],
    "一千年以后": ["A Thousand Years Later", "JJ Lin"],
    "泡沫": ["Bubble", "G.E.M."],
    "句号": ["Full Stop", "G.E.M."],
    "十年": ["Ten Years", "Eason Chan"],
    "浮夸": ["Exaggerated", "Eason Chan"],
    "富士山下": ["Under Mount Fuji", "Eason Chan"],
    "好久不见": ["Long Time No See", "Eason Chan"],
    "演员": ["Actor", "Joker Xue"],
    "模特": ["Model", "Li Ronghao"],
    "李白": ["Li Bai", "Li Ronghao"],
    "老街": ["Old Street", "Li Ronghao"],
    "消愁": ["Relief", "Mao Buyi"],
    "像我这样的人": ["Someone Like Me", "Mao Buyi"],
    "红豆": ["Red Bean", "Faye Wong"],
    "传奇": ["Legend", "Faye Wong"],
    "遇见": ["Encounter", "Stefanie Sun"],
    "勇气": ["Courage", "Fish Leong"],
    "宁夏": ["Ningxia", "Fish Leong"],
    "后来": ["Later", "Rene Liu"],
    "朋友": ["Friends", "Wakin Chau"],
    "心太软": ["Too Softhearted", "Richie Jen"],
    "吻别": ["Goodbye Kiss", "Jacky Cheung"],
    "忘情水": ["Forget Love Water", "Andy Lau"],
    "爱如潮水": ["Love Like Tide", "Jeff Chang"],
    "成都": ["Chengdu", "Zhao Lei"],
    "平凡之路": ["The Ordinary Road", "Pu Shu"],
    "大鱼": ["Big Fish", "Zhou Shen"],
    "起风了": ["The Wind Rises", "Zhou Shen"],
    "芒种": ["Grain in Ear"],
    "赤伶": ["Chi Ling"],
    "牵丝戏": ["Marionette"],
    "权御天下": ["Quan Yu Tian Xia", "Luo Tianyi"],
    "达拉崩吧": ["Dala Benda", "Luo Tianyi"],
    "普通disco": ["Putong Disco", "Luo Tianyi"],
    "九九八十一": ["99 81", "Luo Tianyi"],
    "万神纪": ["Wanshen Ji", "Luo Tianyi"],
    "大氿歌": ["Da Gui Ge", "Luo Tianyi"],
    "霜雪千年": ["Frost and Snow", "Luo Tianyi"],
    "白石溪": ["Baishi Xi", "Luo Tianyi"],
    "千年食谱颂": ["Thousand Year Recipe", "Luo Tianyi"],
    "追光使者": ["Light Chaser", "Luo Tianyi"],
    "星愿": ["Starlight Wish", "Luo Tianyi"],
    "一半一半": ["Half and Half", "Luo Tianyi"],
    "天行健": ["Tian Xing Jian", "Luo Tianyi"],
    "天将降大任": ["Heaven's Mission", "Luo Tianyi"],
    "繁华唱遍": ["Prosperity", "Luo Tianyi"],
    "八辈子": ["Eight Lifetimes", "Luo Tianyi"],
    "天朝文科生": ["Tianchao Liberal Arts", "Luo Tianyi"],
    "天朝理科生": ["Tianchao Science", "Luo Tianyi"],
    "突然的自我": ["Suddenly Self", "Wu Bai"],
    "挪威的森林": ["Norwegian Wood", "Wu Bai"],
    "浪人情歌": ["Wanderer's Love Song", "Wu Bai"],
    "爱情的尽头": ["End of Love", "Wu Bai"],
    "你是我的花朵": ["You Are My Flower", "Wu Bai"],
    "白鸽": ["White Dove", "Wu Bai"],
    "世界第一等": ["First in the World", "Wu Bai"],
    "坚强的理由": ["Reason to Be Strong", "Wu Bai"],
    "被动": ["Passive", "Wu Bai"],
    "牵挂": ["Care", "Wu Bai"],
    "痛哭的人": ["Crying Person", "Wu Bai"],
    "晚风": ["Evening Wind", "Wu Bai"],
    "孤星泪": ["Lone Star Tears", "Wu Bai"],
    "如果这都不算爱": ["If This Is Not Love", "Wu Bai"],
    "你是我的唯一": ["You Are My Only", "Wu Bai"],
    "夏夜晚风": ["Summer Night Wind", "Wu Bai"],
    "树枝孤鸟": ["Lone Bird on a Branch", "Wu Bai"],
    "冲冲冲": ["Go Go Go", "Wu Bai"],
    "煞到你": ["Fall for You", "Wu Bai"],
    "爱情限时批": ["Love Time Limit", "Wu Bai"],
}

# Chinese composer -> English search terms (PDMX composers are English).
COMPOSER_ALIASES: dict[str, list[str]] = {
    "贝多芬": ["Beethoven"],
    "莫扎特": ["Mozart"],
    "巴赫": ["Bach"],
    "肖邦": ["Chopin"],
    "李斯特": ["Liszt"],
    "柴可夫斯基": ["Tchaikovsky"],
    "久石让": ["Joe Hisaishi", "Hisaishi"],
    "坂本龙一": ["Ryuichi Sakamoto", "Sakamoto"],
    "周杰伦": ["Jay Chou"],
    "林俊杰": ["JJ Lin"],
    "邓紫棋": ["G.E.M.", "GEM"],
    "陈奕迅": ["Eason Chan"],
    "五月天": ["Mayday"],
    "薛之谦": ["Joker Xue"],
    "李荣浩": ["Li Ronghao"],
    "毛不易": ["Mao Buyi"],
    "王菲": ["Faye Wong"],
    "张学友": ["Jacky Cheung"],
    "刘德华": ["Andy Lau"],
    "周华健": ["Wakin Chau"],
    "任贤齐": ["Richie Jen"],
    "张信哲": ["Jeff Chang"],
    "孙燕姿": ["Stefanie Sun"],
    "蔡依林": ["Jolin Tsai"],
    "梁静茹": ["Fish Leong"],
    "田馥甄": ["Hebe Tien"],
    "周深": ["Zhou Shen"],
    "赵雷": ["Zhao Lei"],
    "朴树": ["Pu Shu"],
    "李健": ["Li Jian"],
    "宋冬野": ["Song Dongye"],
    "陈粒": ["Chen Li"],
    "伍佰": ["Wu Bai", "Wubai"],
    "洛天依": ["Luo Tianyi", "Tianyi"],
}

# Words that turn a song query into a score-type query; strip them.
_TYPE_WORDS = re.compile(
    r"(钢琴谱|钢琴曲|钢琴|简谱|五线谱|口琴谱|口琴|吉他谱|吉他|六线谱|"
    r"曲谱|乐谱|谱子|原版|完整版|免费|下载|伴奏|指弹|弹唱|谱|"
    r"的歌|歌曲|作品|合集|经典|金曲|热门|最好听|好听)")

_PUNCT = re.compile(r"[\s\u3000·•,，.。!！?？:：;；'\"“”‘’()（）\[\]【】<>《》/\\|+&%#@_-]+")


def _t2s(text: str) -> str:
    if _T2S is None:
        return text
    try:
        return _T2S.convert(text)
    except Exception:  # pragma: no cover
        return text


def normalize_query(text: str) -> str:
    s = unicodedata.normalize("NFKC", str(text or ""))
    s = _t2s(s).strip().lower()
    s = _TYPE_WORDS.sub(" ", s)
    s = _PUNCT.sub(" ", s).strip()
    return re.sub(r"\s+", " ", s)


def _pinyin_forms(text: str) -> set[str]:
    if lazy_pinyin is None:
        return set()
    try:
        full = "".join(lazy_pinyin(text, style=Style.NORMAL))
        initials = "".join(lazy_pinyin(text, style=Style.FIRST_LETTER))
    except Exception:  # pragma: no cover
        return set()
    return {full.lower(), initials.lower()} - {""}


def _build_reverse() -> dict[str, list[str]]:
    rev: dict[str, list[str]] = {}
    for zh, targets in {**TITLE_ALIASES, **COMPOSER_ALIASES}.items():
        for form in _pinyin_forms(zh) | {normalize_query(zh)}:
            if form:
                rev.setdefault(form, targets)
    return rev


_REVERSE = _build_reverse()


def query_variants(q: str) -> list[str]:
    """Ordered search terms: original, simplified, aliases, pinyin hits."""
    raw = str(q or "").strip()
    base = normalize_query(raw)
    out: list[str] = []

    def add(x: str) -> None:
        x = str(x or "").strip()
        if x and x.lower() not in {y.lower() for y in out}:
            out.append(x)

    add(raw)
    add(base)
    for key in (base, raw.strip().lower()):
        for target in TITLE_ALIASES.get(key, []) + COMPOSER_ALIASES.get(key, []):
            add(target)
        for target in _REVERSE.get(key, []):
            add(target)
    # If the query is a longer phrase containing a known alias, keep both the
    # phrase (for B rows) and the alias targets (for A rows).
    for zh, targets in {**TITLE_ALIASES, **COMPOSER_ALIASES}.items():
        nzh = normalize_query(zh)
        if nzh and nzh in base and nzh != base:
            add(zh)
            for target in targets:
                add(target)
    return out


def suggestions(q: str) -> list[str]:
    """Human-friendly search suggestions for the empty/zero-result UI."""
    base = normalize_query(q)
    out: list[str] = []
    for zh, targets in {**TITLE_ALIASES, **COMPOSER_ALIASES}.items():
        nzh = normalize_query(zh)
        if nzh and (nzh == base or nzh in base or base in nzh):
            for target in targets:
                if target not in out:
                    out.append(target)
    return out[:5]


__all__ = ["TITLE_ALIASES", "COMPOSER_ALIASES", "normalize_query",
           "query_variants", "suggestions"]
