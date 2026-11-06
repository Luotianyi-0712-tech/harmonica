"""Textmarks v2 — the one text grammar for 数字谱 / 口琴指法 interchange.

Every producer and consumer of the app's copy-paste text goes through this
module (`docs/v2/contracts.md` §3): the header, the token grammar, the duration
arithmetic, the dual-line block and the fidelity report. `engine.tabparse`,
`engine.numbertab`, `engine.jianputext` and `engine.tabtext` are thin adapters
over it, so a token written by one is read by the other.

Observation: one quarter note = 1.0 beat everywhere (contract convention).

Header (optional, one line)::

    #harp v2 key=C mode=minor meter=4/4 tempo=90 harp=chromatic \\
        harpkey=C pos=1 bend=L2 ob=0

Token::

    token := pitch marks? | bar | "1=C" | "4/4"
    pitch := tab | readable | note_name | jianpu | "0"
    marks := ( "-" | "～" | "_" | "·" | "^" | "^n" | "*N" | "@id" )*

Duration order (contract §3.2): ``base = 1``; each ``_`` halves; each ``·``
multiplies by 1.5; each ``-`` / ``～`` adds one beat; ``*N`` overrides. So
``5_`` = 0.5, ``5-`` = 2, ``5---`` = 4, ``5·`` = 1.5, ``5_·`` = 0.75,
``5*1.25`` = 1.25, and ``5～～～`` = 4 (the legacy spelling of ``5---``).

``^`` alone ties to the next token; ``^3`` marks a triplet member (value ×2/3)
without tying, so three ``5_^3`` fill one beat. Bars: ``|`` single, ``||`` end,
``|:`` / ``||:`` repeat start, ``:|`` / ``:||`` repeat end.

Dual-line block::

    数字谱：5_ 5_ 6 5 | 1- 7_ 6_ 5_
    口琴指法：6↑ 6↑ 7↓ 6↑ | 8↓ 7↓ 6↓ 6↑

The 数字谱 row supplies rhythm + bars, the 口琴指法 row supplies pitches; both
are zipped by musical column (:func:`align_rows`). Legacy app blocks (with the
``C（无升降号） · 基准琴：…`` header) keep working: the key and the harp are
extracted instead of dropped, and a numbers row upgrades rhythm fidelity.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field, replace

from .model import EngineError, Measure, Note, Score, Voice, ERR_FORMAT
from .tables import (CHROMATIC_POSITIONS, DEGREE_ACC, DIATONIC_BLOW_NOTES,
                     DIATONIC_DRAW_NOTES, DIATONIC_L2, DIATONIC_L3, KEY_NAMES,
                     PC_TO_FIFTHS, FIFTHS_TO_PC)

__all__ = [
    "Header", "Marks", "Token", "ParsedText", "TextmarkError", "Block",
    "TEXTMARKS_VERSION", "DEFAULT_HEADER", "DEGREE_SEMITONES",
    "is_header_line", "parse_header", "format_header", "key_to_fifths",
    "fifths_to_key", "spell", "number_for_midi", "note_for_token",
    "parse_marks", "format_marks", "value_of", "marks_for_value", "decompose",
    "legacy_marks", "format_legacy_marks", "format_duration",
    "tokenize", "split_block", "align_rows", "parse_block", "parse", "parse_ex",
    "format", "roundtrip", "fidelity", "compare_scores", "timeline",
    "display_width",
]

TEXTMARKS_VERSION = "2"

#: semitone offset of each 首调 degree 1..7 (major scale)
DEGREE_SEMITONES = (0, 2, 4, 5, 7, 9, 11)

_HARP_KINDS = {"chromatic": "chromatic", "diatonic": "diatonic",
               "tremolo": "tremolo",
               "半音阶": "chromatic", "十孔": "diatonic", "复音": "tremolo"}
_BEND_LEVELS = {"l1": "L1", "l2": "L2", "l3": "L3"}

_RE_HEADER = re.compile(r"^\s*#\s*harp\b\s*(?P<rest>.*)$", re.IGNORECASE)
_RE_KEY_VALUE = re.compile(r"^(?P<key>[A-Za-z_]+)\s*=\s*(?P<value>[^\s]+)$")
_RE_META_KEY = re.compile(r"^1\s*=\s*(?P<key>[^\s]+)$")
_RE_META_METER = re.compile(r"^(?P<num>\d{1,2})/(?P<den>\d{1,2})$")
_RE_KEY_NAME = re.compile(r"^(?P<acc>[#b♯♭]?)(?P<letter>[A-Ga-g])(?P<m>m|minor|min)?$")

_RE_LABEL = re.compile(
    r"^(?P<label>数字谱|简谱|口琴指法|指法|音名谱|tab\s*谱)"
    r"\s*(?:（(?P<kind>[^）]*)）|\((?P<kind2>[^)]*)\))?\s*[:：]\s*(?P<body>.*)$")
_RE_LEGACY_HEADER = re.compile(
    r"^(?P<key>[A-Ga-g][#b♯♭]?m?)\s*（(?P<acc>[^）]*)）\s*·\s*(?P<rest>.*)$")
_RE_LEGACY_HARP = re.compile(r"(?P<kind>半音阶|十孔|复音).*?(?P<key>[A-G][#b]?)\s*调")


class TextmarkError(EngineError):
    """``ERR_FORMAT`` that carries the 1-based token position when known."""

    def __init__(self, message: str, token: str | None = None,
                 index: int | None = None):
        self.token = token
        self.index = index
        where = f"（第 {index} 个 token）" if index else ""
        super().__init__(ERR_FORMAT, f"{message}{where}")


# --------------------------------------------------------------------------
# keys
# --------------------------------------------------------------------------

def _pc_name(pc: int) -> str:
    names = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
    return names[pc % 12]


def _key_parts(name: str) -> tuple[int, str]:
    """``bB`` / ``F#`` / ``Am`` -> (pitch class of the tonic, mode)."""
    text = (name or "").strip().replace("♭", "b").replace("♯", "#")
    m = _RE_KEY_NAME.match(text)
    if not m:
        # ``Db``/``F#`` (letter + suffix) as well as the Chinese ``bD``/``#F``
        # prefix form that jianpu headers normally use.
        m = re.match(r"^(?P<letter>[A-Ga-g])(?P<acc>[#b♯♭])(?P<m>m|minor|min)?$", text)
    if not m:
        raise TextmarkError(f"不认识的调号：{name}", token=name)
    acc = m.group("acc")
    letter = m.group("letter").upper()
    mode = "minor" if m.group("m") else "major"
    base = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}[letter]
    shift = 1 if acc in ("#", "♯") else -1 if acc in ("b", "♭") else 0
    return (base + shift) % 12, mode


def key_to_fifths(name: str, mode: str = "major") -> tuple[int, str]:
    """Key name -> (MusicXML fifths, mode); minor uses its relative major."""
    pc, implied = _key_parts(name)
    mode = implied if implied == "minor" else mode
    fifths = PC_TO_FIFTHS[(pc + 3) % 12] if mode == "minor" else PC_TO_FIFTHS[pc]
    return fifths, mode


def fifths_to_key(fifths: int, mode: str = "major") -> str:
    """MusicXML fifths (+ mode) -> the tonic name written in the header."""
    if mode == "minor":
        return _pc_name((FIFTHS_TO_PC[fifths] - 3) % 12)
    return KEY_NAMES[fifths]


# --------------------------------------------------------------------------
# header
# --------------------------------------------------------------------------

@dataclass
class Header:
    """The optional ``#harp v2`` line, or the defaults when it is absent."""

    key: str | None = None            # tonic name as written: C, bB, A
    mode: str = "major"
    meter: str = "4/4"
    tempo: int = 90
    harp: str = "chromatic"
    harpkey: str | None = None        # instrument key (琴调)
    pos: int = 1
    bend: str = "L2"
    ob: bool = False
    present: bool = False
    version: int = 2
    extra: dict = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

    @property
    def harp_key(self) -> str:
        return self.harpkey or "C"

    def fifths(self) -> int:
        return key_to_fifths(self.key or "C", self.mode)[0]

    def tonic_pc(self) -> int:
        """Pitch class of degree 1 (minor: the relative major, 国内惯例)."""
        return FIFTHS_TO_PC[self.fifths()]


def is_header_line(line: str) -> bool:
    return bool(_RE_HEADER.match(line or ""))


def _harp_kind_from_text(text: str) -> str | None:
    for word, kind in (("半音阶", "chromatic"), ("十孔", "diatonic"),
                       ("复音", "tremolo")):
        if word in text:
            return kind
    return None


def parse_header(line: str) -> Header:
    """Parse one ``#harp v2 ...`` line; unknown keys become warnings."""
    m = _RE_HEADER.match(line or "")
    if not m:
        raise TextmarkError("不是 textmarks 头：#harp 行")
    header = Header(present=True)
    tokens = m.group("rest").strip().split()
    if tokens and re.fullmatch(r"v?\d+", tokens[0], re.IGNORECASE):
        header.version = int(tokens[0].lstrip("vV"))
        tokens = tokens[1:]
    known = {"key", "mode", "meter", "tempo", "harp", "harpkey", "pos",
             "bend", "ob"}
    for tok in tokens:
        kv = _RE_KEY_VALUE.match(tok)
        if not kv:
            header.warnings.append(f"头里忽略的片段：{tok}")
            continue
        name = kv.group("key").lower()
        value = kv.group("value")
        if name not in known:
            header.extra[name] = value
            header.warnings.append(f"头里未知字段：{name}")
            continue
        if name == "key":
            pc, implied = _key_parts(value)
            header.key = value
            if implied == "minor":
                header.mode = "minor"
        elif name == "mode":
            if value.lower() not in ("major", "minor"):
                raise TextmarkError(f"头里 mode 只能是 major/minor：{value}")
            header.mode = value.lower()
        elif name == "meter":
            meter = _RE_META_METER.match(value)
            if not meter:
                raise TextmarkError(f"头里 meter 不合法：{value}")
            header.meter = f"{int(meter.group('num'))}/{int(meter.group('den'))}"
        elif name == "tempo":
            try:
                header.tempo = int(round(float(value)))
            except ValueError:
                raise TextmarkError(f"头里 tempo 不是数字：{value}")
            if header.tempo <= 0:
                raise TextmarkError(f"头里 tempo 必须为正：{value}")
        elif name == "harp":
            kind = _HARP_KINDS.get(value.lower())
            if not kind:
                raise TextmarkError(
                    f"头里 harp 只能是 chromatic/diatonic/tremolo：{value}")
            header.harp = kind
        elif name == "harpkey":
            _key_parts(value)
            header.harpkey = value
        elif name == "pos":
            try:
                header.pos = int(value)
            except ValueError:
                raise TextmarkError(f"头里 pos 不是整数：{value}")
        elif name == "bend":
            level = _BEND_LEVELS.get(value.lower())
            if not level:
                raise TextmarkError(f"头里 bend 只能是 L1/L2/L3：{value}")
            header.bend = level
        elif name == "ob":
            low = value.lower()
            if low in ("1", "true", "yes", "是"):
                header.ob = True
            elif low in ("0", "false", "no", "否"):
                header.ob = False
            else:
                raise TextmarkError(f"头里 ob 只能是 0/1：{value}")
    return header


def format_header(header: Header) -> str:
    """Canonical ``#harp v2 ...`` line (always replays every field)."""
    key = header.key or "C"
    parts = [
        f"key={key}",
        f"mode={header.mode}",
        f"meter={header.meter}",
        f"tempo={header.tempo}",
        f"harp={header.harp}",
        f"harpkey={header.harp_key}",
        f"pos={header.pos}",
        f"bend={header.bend}",
        f"ob={1 if header.ob else 0}",
    ]
    return "#harp v2 " + " ".join(parts)


def _header_from_legacy(line: str) -> Header | None:
    """``C（无升降号） · 基准琴：12 孔 C 调半音阶`` -> Header."""
    m = _RE_LEGACY_HEADER.match(line.strip())
    if not m:
        return None
    header = Header(present=False)
    key = m.group("key")
    if key.endswith("m"):
        header.mode = "minor"
        key = key[:-1]
    header.key = key
    rest = m.group("rest")
    kind = _harp_kind_from_text(rest)
    if kind:
        header.harp = kind
    hm = _RE_LEGACY_HARP.search(rest)
    if hm:
        header.harpkey = hm.group("key")
    return header


# --------------------------------------------------------------------------
# marks (the duration suffix)
# --------------------------------------------------------------------------

@dataclass
class Marks:
    underlines: int = 0      # each `_` halves the base
    dots: int = 0            # each `·` multiplies by 1.5
    dashes: int = 0          # each `-` / `～` adds one beat
    explicit: float | None = None   # `*N` overrides everything
    tie: bool = False        # `^` -> tie to the next token
    tuplet: tuple[int, int] | None = None   # `^3` -> (3, 2)
    event_id: str = ""

    def copy(self) -> "Marks":
        return replace(self)


def _snap(value: float) -> float:
    rounded = round(float(value), 9)
    if abs(rounded - round(rounded)) < 1e-9:
        return float(round(rounded))
    return rounded


def value_of(marks: Marks) -> float:
    """Duration in quarter-note units (contract §3.2)."""
    if marks.explicit is not None:
        return _snap(marks.explicit)
    base = 1.0 / (2 ** marks.underlines)
    base *= 1.5 ** marks.dots
    if marks.tuplet:
        actual, normal = marks.tuplet
        if actual:
            base *= normal / actual
    return _snap(base + marks.dashes)


def _parse_number(raw: str) -> float:
    if "/" in raw:
        num, den = raw.split("/", 1)
        if float(den) == 0:
            raise TextmarkError(f"拍数分母不能为 0：{raw}")
        return float(num) / float(den)
    return float(raw)


def parse_marks(text: str) -> Marks:
    """Parse a marks suffix; raises :class:`TextmarkError` on garbage."""
    marks = Marks()
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch in "-～":
            marks.dashes += 1
            i += 1
        elif ch == "_":
            marks.underlines += 1
            i += 1
        elif ch == "·":
            marks.dots += 1
            i += 1
        elif ch == "^":
            i += 1
            m = re.match(r"\d+", text[i:])
            if m:
                actual = int(m.group(0))
                if actual < 2 or actual > 16:
                    raise TextmarkError(f"连音数不合法：^{actual}")
                marks.tuplet = (actual, 2)
                i += len(m.group(0))
            else:
                marks.tie = True
        elif ch == "*":
            i += 1
            m = re.match(r"\d+(?:\.\d+)?(?:/\d+)?", text[i:])
            if not m:
                raise TextmarkError("'*' 后面要跟拍数，例如 *1.25 或 *2/3")
            marks.explicit = _parse_number(m.group(0))
            i += len(m.group(0))
        elif ch == "@":
            i += 1
            m = re.match(r"[A-Za-z0-9_-]+", text[i:])
            if not m:
                raise TextmarkError("'@' 后面要跟事件 id")
            marks.event_id = m.group(0)
            i += len(m.group(0))
        else:
            raise TextmarkError(f"无法识别的时值记号：'{text}'")
    return marks


def format_marks(marks: Marks, *, dash: str = "-", with_id: bool = True) -> str:
    """Marks -> suffix string (dash, underline, dot, tuplet, explicit, id)."""
    out = [dash * marks.dashes, "_" * marks.underlines, "·" * marks.dots]
    if marks.tuplet:
        out.append(f"^{marks.tuplet[0]}")
    elif marks.explicit is not None:
        out.append("*" + format_number(marks.explicit))
    if with_id and marks.event_id:
        out.append("@" + marks.event_id)
    return "".join(out)


def format_number(value: float) -> str:
    if abs(value - round(value)) < 1e-9:
        return str(int(round(value)))
    return f"{value:.6f}".rstrip("0").rstrip(".") or "0"


#: single-token values, largest first (greedy decomposition)
_STANDARD_VALUES = (4.0, 3.0, 2.0, 1.5, 1.0, 0.75, 0.5, 0.375, 0.25,
                    0.1875, 0.125, 0.09375, 0.0625)


def marks_for_value(value: float) -> Marks | None:
    """Marks for a value representable in ONE token, else ``None``.

    Integer values >= 2 use 增时线 (``-``); 1.5 uses the dot; values below 1
    use ``_`` plus at most one dot. Mixed forms such as 2.5 are *not* single
    tokens — ``-`` means "+1 beat" (contract §3.2), so ``5-_`` reads 1.5, and
    jianpu writes 2.5 as a standard value tied to the remainder.
    """
    v = _snap(value)
    if v <= 0:
        return None
    if v >= 2 and abs(v - round(v)) < 1e-9:
        dashes = int(round(v)) - 1
        return Marks(dashes=dashes) if dashes <= 7 else None
    if abs(v - 1.0) < 1e-9:
        return Marks()
    if abs(v - 1.5) < 1e-9:
        return Marks(dots=1)
    for underlines in (1, 2, 3, 4):
        for dots in (0, 1):
            if abs(v - (2.0 ** -underlines) * (1.5 ** dots)) < 1e-9:
                return Marks(underlines=underlines, dots=dots)
    return None


def decompose(value: float) -> list[float]:
    """Split a duration into standard values that a tie chain can express."""
    v = _snap(value)
    if v <= 0:
        return []
    parts: list[float] = []
    remaining = v
    for _ in range(8):
        if remaining < 1e-9:
            break
        if marks_for_value(remaining) is not None:
            parts.append(_snap(remaining))
            break
        for candidate in _STANDARD_VALUES:
            if candidate <= remaining + 1e-9:
                parts.append(candidate)
                remaining = _snap(remaining - candidate)
                break
        else:
            return [_snap(v)]
    if remaining > 1e-6:
        return [_snap(v)]
    return parts


def legacy_marks(value: float) -> tuple[int, int, int]:
    """``(ties, underlines, dots)`` — the v1 ``numbertab`` convention.

    ``value = (1/2**underlines) * (2 - 2**-dots) + ties``; a tie is one whole
    beat, which is how the v1 app wrote ``5～～_`` for 2.5 beats.
    """
    v = max(0.0, _snap(value))
    if v <= 1e-9:
        return (0, 0, 0)
    whole = int(v)
    if abs(v - whole) < 1e-9:
        return (max(0, whole - 1), 0, 0)
    frac = _snap(v - whole)
    for underlines in (0, 1, 2, 3, 4):
        for dots in (0, 1):
            if abs(frac - (2.0 ** -underlines) * (1.5 ** dots)) < 1e-9:
                return (whole, underlines, dots)
    underlines = max(1, min(int(round(-math.log2(frac))), 3)) if 0 < frac < 1 else 0
    return (whole, underlines, 0)


def format_legacy_marks(value: float) -> str:
    """v1 suffix: ties first (``～``), then ``_``, then ``·``."""
    ties, underlines, dots = legacy_marks(value)
    return "～" * ties + "_" * underlines + "·" * dots


def format_duration(value: float, *, dash: str = "-") -> tuple[list[str], bool]:
    """Value -> one suffix per tied token, plus whether it had to split."""
    single = marks_for_value(value)
    if single is not None:
        return ([format_marks(single, dash=dash)], False)
    parts = decompose(value)
    if len(parts) <= 1:
        return ([f"*{format_number(_snap(value))}"], False)
    suffixes: list[str] = []
    for i, part in enumerate(parts):
        marks = marks_for_value(part) or Marks(explicit=part)
        if i < len(parts) - 1:
            marks.tie = True
        suffixes.append(format_marks(marks, dash=dash))
    return (suffixes, True)


# --------------------------------------------------------------------------
# pitch
# --------------------------------------------------------------------------

def _ten_hole_map() -> dict[str, int]:
    table: dict[str, int] = {}
    for i, pitch in enumerate(DIATONIC_BLOW_NOTES):
        table.setdefault(f"{i + 1}b", pitch)
    for i, pitch in enumerate(DIATONIC_DRAW_NOTES):
        table.setdefault(f"{i + 1}d", pitch)
    for midi, tab in {**DIATONIC_L2, **DIATONIC_L3}.items():
        table.setdefault(tab, midi)
    return table


_TENHOLE = _ten_hole_map()
_CHROMATIC = {tab: midi for midi, tab in CHROMATIC_POSITIONS.items()}

_RE_TEN = re.compile(r"^(?P<hole>\d{1,2})(?P<breath>[bd])(?:-(?P<bend>\d))?$")
_RE_TEN_OB = re.compile(r"^OB(?P<hole>\d{1,2})$")
_RE_ALIAS_DASH = re.compile(r"^-(?P<hole>\d{1,2})(?P<breath>[bd]?)$")
_RE_ALIAS_QUOTE = re.compile(r"^(?P<hole>\d{1,2})(?P<q>'{1,3})$")
_RE_CHROM = re.compile(r"^(?P<hole>\d{1,2})(?P<breath>[BD])(?P<slide>s?)$")
_RE_NOTE = re.compile(r"^(?P<letter>[A-Ga-g])(?P<acc>[#b♯♭]?)(?P<oct>-?\d)$")
_RE_READ = re.compile(
    r"^(?P<hole>\d{1,2})\s*(?P<arrow>↑|↓|吹|吸)\s*"
    r"(?:(?P<slide>滑)|(?P<ob>超)|弯\s*(?P<bend>\d))?$")
_RE_READ_OB = re.compile(r"^(?P<hole>\d{1,2})\s*超$")
_RE_DIGIT = re.compile(
    r"^(?P<acc>[#b♮♯♭]?)(?P<open>[\(（]*)(?P<digit>[0-7])(?P<close>[\)）]*)$")
_RE_DIGIT_HIGH = re.compile(
    r"^(?P<acc>[#b♮♯♭]?)(?P<open>【*)(?P<digit>[0-7])(?P<close>】*)$")

_NOTE_PC = {"C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4,
            "F": 5, "F#": 6, "Gb": 6, "G": 7, "G#": 8, "Ab": 8, "A": 9,
            "A#": 10, "Bb": 10, "B": 11}

_REST_WORDS = {"0", "休", "x", "X", "×"}


def _canonical_tab(token: str) -> str | None:
    m = _RE_TEN.match(token)
    if m:
        bend = m.group("bend")
        return f"{m.group('hole')}{m.group('breath')}" + (f"-{bend}" if bend else "")
    m = _RE_TEN_OB.match(token)
    if m:
        return f"OB{m.group('hole')}"
    m = _RE_ALIAS_DASH.match(token)
    if m:
        return f"{m.group('hole')}d-1"
    m = _RE_ALIAS_QUOTE.match(token)
    if m:
        return f"{m.group('hole')}d-{len(m.group('q'))}"
    m = _RE_CHROM.match(token)
    if m:
        return f"{m.group('hole')}{m.group('breath')}{'s' if m.group('slide') else ''}"
    return None


def _readable_to_canonical(token: str, kind: str) -> str | None:
    m = _RE_READ_OB.match(token)
    if m:
        return f"OB{m.group('hole')}" if kind in ("ten-hole", "position") else None
    m = _RE_READ.match(token)
    if not m:
        return None
    hole = m.group("hole")
    blow = m.group("arrow") in ("↑", "吹")
    if m.group("slide"):
        return f"{hole}{'B' if blow else 'D'}s" if kind == "chromatic" else None
    if m.group("ob"):
        return f"OB{hole}" if kind in ("ten-hole", "position") else None
    if m.group("bend"):
        return f"{hole}{'b' if blow else 'd'}-{m.group('bend')}"
    if kind == "chromatic":
        return f"{hole}{'B' if blow else 'D'}"
    if kind == "ten-hole":
        return f"{hole}{'b' if blow else 'd'}"
    return None


def _match_pitch(text: str) -> tuple[str, str] | None:
    """Split a token into (kind, pitch_text); the marks suffix is left over."""
    if text in _REST_WORDS:
        return ("rest", text)
    patterns = (("tab", _RE_TEN_OB), ("tab", _RE_TEN),
                ("tab", _RE_ALIAS_QUOTE), ("tab", _RE_ALIAS_DASH),
                ("tab", _RE_CHROM), ("readable", _RE_READ_OB),
                ("readable", _RE_READ), ("note", _RE_NOTE),
                ("digit", _RE_DIGIT_HIGH), ("digit", _RE_DIGIT))
    for kind, regex in patterns:
        m = regex.match(text)
        if m:
            return (kind, m.group(0))
    # The pitch regexes anchor at ``$`` (so ``3d-2`` is one tab). A duration
    # mark suffix (``5_``, ``4B·``, ``5*1.25``) makes the full match fail, so
    # retry with the suffix stripped at the rightmost mark character.
    for pos in range(len(text) - 1, 0, -1):
        if text[pos] not in "-～_·^@*":
            continue
        head = text[:pos]
        for kind, regex in patterns:
            m = regex.match(head)
            if m and m.group(0) == head:
                return (kind, head)
    return None


def classify_pitch(pitch: str) -> str | None:
    """``ten-hole`` / ``chromatic`` / ``note-names`` / ``digit`` / ``position``."""
    if pitch in _REST_WORDS:
        return "position"
    read = _RE_READ.match(pitch)
    if read:
        if read.group("ob") or read.group("bend"):
            return "ten-hole"
        if read.group("slide"):
            return "chromatic"
        return "position"
    if _RE_READ_OB.match(pitch):
        return "ten-hole"
    if _RE_DIGIT.match(pitch) or _RE_DIGIT_HIGH.match(pitch):
        return "digit"
    if _RE_NOTE.match(pitch):
        return "note-names"
    canon = _canonical_tab(pitch)
    if canon is None:
        return None
    if canon in _TENHOLE:
        return "ten-hole"
    if canon in _CHROMATIC:
        return "chromatic"
    return None


def _digit_to_midi(pitch: str, tonic_pc: int) -> int:
    m = _RE_DIGIT_HIGH.match(pitch) or _RE_DIGIT.match(pitch)
    assert m is not None
    digit = int(m.group("digit"))
    if digit == 0:
        return -1
    acc = {"": 0, "#": 1, "♯": 1, "b": -1, "♭": -1, "♮": 0}[m.group("acc")]
    open_, close = m.group("open") or "", m.group("close") or ""
    if open_ and open_[0] in "(（":
        layers = -len(open_)
    elif close:
        layers = len(close)
    elif open_:
        layers = len(open_)
    else:
        layers = 0
    offset = DEGREE_SEMITONES[digit - 1] + acc
    # v2 jianpu convention: plain 1 = tonic in octave 4 (C4 for C major).
    return 60 + ((tonic_pc + offset) % 12) + 12 * layers


def _harp_shift(harp_key: str) -> int:
    """Semitone shift from a C instrument, folded to the nearest octave."""
    shift = _key_parts(harp_key)[0] % 12
    return shift - 12 if shift > 6 else shift


def note_for_token(pitch: str, *, kind: str | None = None,
                   header: Header | None = None,
                   tonic_pc: int | None = None,
                   harp_aware: bool = True) -> int | None:
    """Pitch text -> MIDI (``None`` when unresolved)."""
    header = header or DEFAULT_HEADER
    if pitch in _REST_WORDS:
        return None
    if _RE_DIGIT.match(pitch) or _RE_DIGIT_HIGH.match(pitch):
        tonic = header.tonic_pc() if tonic_pc is None else tonic_pc
        midi = _digit_to_midi(pitch, tonic)
        return None if midi < 0 else midi
    if _RE_NOTE.match(pitch):
        m = _RE_NOTE.match(pitch)
        letter = m.group("letter").upper() + m.group("acc").replace("♯", "#").replace("♭", "b")
        pc = _NOTE_PC.get(letter)
        return None if pc is None else 12 * (int(m.group("oct")) + 1) + pc
    resolved = kind if kind not in (None, "position") else classify_pitch(pitch)
    if resolved == "position":
        # Plain readable arrows (``6↑``) are ambiguous; the app's default is the
        # 12-hole C chromatic unless the block header names another harp.
        resolved = "ten-hole" if header.harp in ("diatonic", "tremolo") else "chromatic"
    midi: int | None
    if resolved == "ten-hole":
        canon = _canonical_tab(pitch) or _readable_to_canonical(pitch, "ten-hole")
        midi = _TENHOLE.get(canon) if canon else None
    elif resolved == "chromatic":
        canon = _canonical_tab(pitch) or _readable_to_canonical(pitch, "chromatic")
        midi = _CHROMATIC.get(canon) if canon else None
    elif resolved == "note-names":
        midi = note_for_token(pitch, kind="note")
    else:
        midi = None
    if midi is not None and harp_aware and header.harpkey:
        midi += _harp_shift(header.harp_key)
    return midi


_SHARP_SPELL = {1: "#1", 3: "#2", 6: "#4", 8: "#5", 10: "#6"}


def spell(rel: int, *, prefer: str = "flat") -> tuple[str, str]:
    """Pitch class relative to the tonic -> (digit, accidental)."""
    rel %= 12
    table = _SHARP_SPELL if prefer in ("sharp", "auto") else {}
    text = table.get(rel, DEGREE_ACC[rel])
    return text[-1], text[:-1]


def number_for_midi(midi: int, tonic_pc: int, *, prefer: str = "flat",
                    base_octave: int = 4) -> str:
    """MIDI -> 数字谱 pitch text (octave wraps count octaves around C5..B5)."""
    digit, acc = spell((midi - tonic_pc) % 12, prefer=prefer)
    layer = midi // 12 - (base_octave + 1)
    if layer > 0:
        return "【" * layer + acc + digit + "】" * layer
    if layer < 0:
        return "(" * (-layer) + acc + digit + ")" * (-layer)
    return acc + digit


# --------------------------------------------------------------------------
# tokens
# --------------------------------------------------------------------------

@dataclass
class Token:
    raw: str
    kind: str                 # tab|readable|note|digit|rest|bar|meta|hold
    index: int = 0
    pitch: str = ""
    marks: Marks = field(default_factory=Marks)
    duration: float = 1.0
    bar: str = ""
    meta: tuple[str, str] | None = None

    @property
    def is_bar(self) -> bool:
        return self.kind == "bar"

    @property
    def is_rest(self) -> bool:
        return self.kind == "rest"


_BAR_FORMS = ("||:", ":||", "|:", ":|", "||", "|")


def _bar_kind(token: str) -> str | None:
    if token == "|":
        return "single"
    if token in ("||", "|.|"):
        return "end"
    if token.startswith("|") and token.endswith(":"):
        return "repeat_start"
    if token.startswith(":") and token.endswith("|"):
        return "repeat_end"
    return None


def _split_attached(token: str) -> list[str] | None:
    """Split ``5|`` / ``|:5`` / ``5:|`` into a bar plus a musical token."""
    for form in _BAR_FORMS:
        if token.endswith(form) and len(token) > len(form):
            head = token[: -len(form)]
            if head in _REST_WORDS or _match_pitch(head):
                return [head, form]
            nested = _split_attached(head)
            if nested:
                return nested + [form]
        if token.startswith(form) and len(token) > len(form):
            tail = token[len(form):]
            if tail in _REST_WORDS or _match_pitch(tail):
                return [form, tail]
    return None


def tokenize(text: str, *, dash_is_hold: bool = False) -> list[Token]:
    """Split one line into tokens, keeping bars, meta and hold tokens."""
    raw_tokens = [t for t in re.split(r"[ \t\r\n\u3000]+", (text or "").strip()) if t]
    if not raw_tokens:
        return []
    expanded: list[str] = []
    for tok in raw_tokens:
        if tok == "|":
            expanded.append("|")
            continue
        parts = _split_attached(tok)
        expanded.extend(parts if parts else [tok])

    tokens: list[Token] = []
    for i, raw in enumerate(expanded, start=1):
        bar = _bar_kind(raw)
        if bar:
            tokens.append(Token(raw=raw, kind="bar", index=i, bar=bar))
            continue
        if raw in ("-", "—") and dash_is_hold:
            tokens.append(Token(raw=raw, kind="hold", index=i, duration=1.0))
            continue
        meta = _RE_META_KEY.match(raw)
        if meta:
            tokens.append(Token(raw=raw, kind="meta", index=i,
                                meta=("key", meta.group("key"))))
            continue
        meta = _RE_META_METER.match(raw)
        if meta:
            tokens.append(Token(raw=raw, kind="meta", index=i,
                                meta=("meter",
                                      f"{int(meta.group('num'))}/{int(meta.group('den'))}")))
            continue
        if raw in _REST_WORDS:
            tokens.append(Token(raw=raw, kind="rest", index=i, pitch=raw))
            continue
        if "?" in raw:
            raise TextmarkError(
                "文本里的「?」表示未解决的音（改音/缺音未处理），请先在复核面板处理后导出",
                token=raw, index=i)
        matched = _match_pitch(raw)
        if matched is None:
            raise TextmarkError(f"无法识别的记号 '{raw}'", token=raw, index=i)
        kind, pitch = matched
        try:
            marks = parse_marks(raw[len(pitch):])
        except TextmarkError:
            raise TextmarkError(f"无法识别的记号 '{raw}'", token=raw, index=i)
        tokens.append(Token(raw=raw, kind=kind, index=i, pitch=pitch,
                            marks=marks, duration=value_of(marks)))
    return tokens


# --------------------------------------------------------------------------
# block splitting
# --------------------------------------------------------------------------

@dataclass
class Block:
    header: Header
    number_text: str = ""
    tab_text: str = ""
    note_text: str = ""
    meta_text: str = ""
    has_header_line: bool = False
    saw_number_line: bool = False
    saw_tab_line: bool = False
    warnings: list[str] = field(default_factory=list)


def _default_header() -> Header:
    return Header()


def split_block(text: str, *, allow_number_only: bool = False) -> Block:
    """Separate the optional header / label lines from the token rows."""
    header = _default_header()
    block = Block(header=header)
    header_seen = False
    plain: list[str] = []
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line or line.startswith("# ") or line.startswith("##"):
            continue
        if is_header_line(line):
            parsed = parse_header(line)
            if header_seen:
                parsed.warnings.append("重复的 #harp 头，使用最后一条")
            header = parsed
            header_seen = True
            block.has_header_line = True
            block.warnings.extend(parsed.warnings)
            continue
        legacy = _header_from_legacy(line)
        if legacy is not None:
            block.meta_text = line
            if not header_seen:
                header.key = legacy.key
                header.mode = legacy.mode
                header.harp = legacy.harp
                header.harpkey = legacy.harpkey
            continue
        m = _RE_LABEL.match(line)
        if m:
            label = m.group("label")
            body = m.group("body").strip()
            kind = _harp_kind_from_text(m.group("kind") or m.group("kind2") or "")
            if kind:
                header.harp = kind
            if label in ("口琴指法", "指法"):
                block.tab_text = (block.tab_text + " " + body).strip()
                block.saw_tab_line = True
            elif label in ("数字谱", "简谱"):
                block.number_text = (block.number_text + " " + body).strip()
                block.saw_number_line = True
            elif label == "音名谱":
                block.note_text = (block.note_text + " " + body).strip()
            else:
                plain.append(body)
            continue
        plain.append(line)
    if plain:
        body = " ".join(plain).strip()
        if block.saw_number_line and not block.saw_tab_line:
            block.tab_text = (block.tab_text + " " + body).strip()
        elif block.saw_tab_line:
            block.tab_text = (block.tab_text + " " + body).strip()
        else:
            block.tab_text = body
            block.saw_tab_line = True
    if (block.saw_number_line and not block.saw_tab_line
            and not block.note_text and not allow_number_only):
        raise TextmarkError(
            "只粘贴了「数字谱」行；请连同「口琴指法」行一起粘贴，或直接粘贴指法")
    block.header = header
    return block


# --------------------------------------------------------------------------
# alignment
# --------------------------------------------------------------------------

def _musical(tokens: list[Token]) -> list[Token]:
    return [t for t in tokens if not t.is_bar and t.kind != "meta"]


def align_rows(number_tokens: list[Token],
               tab_tokens: list[Token]) -> list[tuple[Token, Token]]:
    """Zip the 数字谱 row (rhythm) with the 口琴指法 row (pitch).

    Column counts must match; on mismatch the rows are retried measure by
    measure and only then rejected, naming the first bad column.
    """
    num_cols = _musical(number_tokens)
    tab_cols = _musical(tab_tokens)
    if len(num_cols) == len(tab_cols):
        return list(zip(num_cols, tab_cols))

    def segments(tokens: list[Token]) -> list[list[Token]]:
        out: list[list[Token]] = [[]]
        for tok in tokens:
            if tok.is_bar:
                out.append([])
            elif tok.kind != "meta":
                out[-1].append(tok)
        return out

    num_segs, tab_segs = segments(number_tokens), segments(tab_tokens)
    num_lens = [len(s) for s in num_segs]
    tab_lens = [len(s) for s in tab_segs]
    if len(num_segs) == len(tab_segs) and num_lens == tab_lens:
        pairs: list[tuple[Token, Token]] = []
        for ns, ts in zip(num_segs, tab_segs):
            pairs.extend(zip(ns, ts))
        return pairs
    for i in range(min(len(num_lens), len(tab_lens))):
        if num_lens[i] != tab_lens[i]:
            column = sum(num_lens[:i]) + 1
            raise TextmarkError(
                f"「数字谱」与「口琴指法」行在第 {column} 列对不齐"
                f"（本小节 {num_lens[i]} 对 {tab_lens[i]}）")
    column = min(len(num_cols), len(tab_cols)) + 1
    raise TextmarkError(
        f"「数字谱」{len(num_cols)} 列与「口琴指法」{len(tab_cols)} 列对不齐，"
        f"从第 {column} 列开始缺列")


# --------------------------------------------------------------------------
# score assembly
# --------------------------------------------------------------------------

@dataclass
class ParsedText:
    score: Score
    header: Header
    fidelity: dict
    warnings: list[str] = field(default_factory=list)

    def __iter__(self):
        return iter((self.score, self.fidelity))


def _meter_beats(meter: str) -> float:
    try:
        num, den = meter.split("/")
        return float(num) * 4.0 / float(den)
    except (ValueError, ZeroDivisionError):
        return 4.0


def _apply_meta(tokens: list[Token], header: Header) -> None:
    for tok in tokens:
        if tok.kind != "meta" or not tok.meta:
            continue
        name, value = tok.meta
        if name == "key":
            pc, implied = _key_parts(value)
            header.key = value
            if implied == "minor":
                header.mode = "minor"
        elif name == "meter":
            header.meter = value


def _linear_items(num_tokens: list[Token],
                  tab_tokens: list[Token] | None) -> list[tuple]:
    """Numbers own the timeline (bars included); tabs fill the pitches."""
    tab_iter = iter(_musical(tab_tokens)) if tab_tokens is not None else None
    items: list[tuple] = []
    for tok in num_tokens:
        if tok.is_bar:
            items.append(("bar", tok.bar))
        elif tok.kind == "meta":
            continue
        else:
            items.append(("event", tok, next(tab_iter, None) if tab_iter else None))
    return items


def _assemble(items: list[tuple], *, header: Header, fmt: str,
              default_kind: str | None = None) -> ParsedText:
    score = Score(fifths=header.fifths(), mode=header.mode, meter=header.meter,
                  tempo=header.tempo)
    voice = Voice("数字谱" if fmt == "number" else "口琴指法")
    score.voices.append(voice)
    tonic = header.tonic_pc()

    notes: list[Note] = []
    rests: list[Note] = []
    measures: list[Measure] = []
    position = 0.0
    number = 1
    start = 0.0
    beats = 0.0
    left_repeat = False
    last_event: Note | None = None
    kind_seen: set[str] = set()

    def close(term: str) -> None:
        nonlocal number, start, beats, left_repeat, measures
        if beats <= 1e-9:
            if measures and term in ("end", "repeat_end"):
                measures[-1].barline = term
            return
        barline = "repeat_start" if left_repeat else term
        measures.append(Measure(number=number, start=start, beats=beats,
                                barline=barline))
        number += 1
        start = position
        beats = 0.0
        left_repeat = False

    for item in items:
        if item[0] == "bar":
            kind = item[1]
            if kind == "repeat_start":
                close("single")
                left_repeat = True
            else:
                close(kind)
            continue
        _, num_tok, tab_tok = item
        source = num_tok if num_tok is not None else tab_tok
        assert source is not None
        duration = source.duration

        if source.kind == "hold":
            if last_event is None:
                raise TextmarkError(
                    "延音线 '-' 出现在第 1 个 token，前面没有音",
                    token=source.raw, index=source.index)
            last_event.duration = _snap(last_event.duration + duration)
            position = _snap(position + duration)
            beats = _snap(beats + duration)
            continue

        is_rest = bool(num_tok is not None and num_tok.is_rest) or \
            bool(num_tok is None and tab_tok is not None and tab_tok.is_rest)
        if is_rest:
            if (rests and abs(rests[-1].start + rests[-1].duration - position) < 1e-9
                    and rests[-1].measure == number):
                rests[-1].duration = _snap(rests[-1].duration + duration)
                last_event = rests[-1]
            else:
                rest = Note(midi=0, start=position, duration=duration,
                            measure=number, is_rest=True)
                rests.append(rest)
                last_event = rest
        else:
            pitch_tok = tab_tok if tab_tok is not None and not tab_tok.is_rest else num_tok
            if pitch_tok is None:
                pitch_tok = source
            kind = classify_pitch(pitch_tok.pitch)
            if kind:
                kind_seen.add(kind)
            midi = note_for_token(pitch_tok.pitch,
                                  kind=default_kind or kind, header=header,
                                  tonic_pc=tonic)
            if midi is None:
                raise TextmarkError(f"无法识别的记号 '{pitch_tok.pitch}'",
                                    token=pitch_tok.raw, index=pitch_tok.index)
            note = Note(midi=midi, start=position, duration=duration,
                        measure=number, tie_to_next=source.marks.tie,
                        tuplet=source.marks.tuplet, id=source.marks.event_id)
            notes.append(note)
            last_event = note
        position = _snap(position + duration)
        beats = _snap(beats + duration)

    close("single")
    if not measures:
        measures.append(Measure(number=1, start=0.0, beats=beats,
                                barline="single"))

    if fmt != "number" and len(kind_seen) > 1 and default_kind is None:
        raise TextmarkError("混合了多种记法，请选择输入格式")

    voice.notes = notes
    score.rests = rests
    score.measures = measures
    meter_beats = _meter_beats(header.meter)
    if measures[0].beats < meter_beats - 1e-9:
        measures[0].pickup = True
        score.pickup_beats = measures[0].beats
    for measure in measures:
        if (not measure.pickup and measure.beats > 1e-9
                and abs(measure.beats - meter_beats) > 1e-6):
            score.warnings.append(
                f"第 {measure.number} 小节 {measure.beats:g} 拍，"
                f"与拍号 {header.meter} 的 {meter_beats:g} 拍不符")
    _mark_triplets(sorted(notes + rests, key=lambda n: n.start))
    _apply_ties(notes)

    lost: list[str] = []
    if not header.present:
        lost.append("缺少调号/拍号/速度，使用默认值")
    if fmt == "tab-only":
        lost.append("tab 输入每音 1 拍")
    if header.harp == "tremolo":
        lost.append("复音输入已折叠为单旋律")
    if header.mode == "minor" and not header.present:
        score.warnings.append("minor 无 mode 头，按 major 处理")

    score.key_explicit = header.key is not None
    score.time_explicit = header.present
    score.source = {"kind": "text", "name": "", "url": None, "license": None,
                    "header": header, "fmt": fmt, "tonic_pc": tonic}
    parsed = ParsedText(score=score, header=header, fidelity={},
                        warnings=list(score.warnings))
    parsed.fidelity = fidelity(
        pitch_equal=True,
        rhythm_equal=fmt != "tab-only",
        key_equal=header.key is not None,
        lost=lost, measures=measures)
    return parsed


def _mark_triplets(events: list[Note]) -> None:
    """Mark runs of 3 equal durations whose sum is a power-of-two beat count."""
    i, n = 0, len(events)
    while i + 2 < n:
        a, b, c = events[i], events[i + 1], events[i + 2]
        same = (abs(a.duration - b.duration) < 1e-9
                and abs(b.duration - c.duration) < 1e-9)
        contiguous = (abs(a.start + a.duration - b.start) < 1e-9
                      and abs(b.start + b.duration - c.start) < 1e-9)
        total = _snap(3 * a.duration)
        if (same and contiguous and None in (a.tuplet, b.tuplet, c.tuplet)
                and any(abs(total - p) < 1e-9
                        for p in (0.5, 1.0, 2.0, 4.0, 8.0))):
            for event in (a, b, c):
                event.tuplet = (3, 2)
            i += 3
            continue
        i += 1


def _apply_ties(notes: list[Note]) -> None:
    for prev, cur in zip(notes, notes[1:]):
        if prev.tie_to_next and prev.midi == cur.midi:
            cur.tie_from_prev = True


# --------------------------------------------------------------------------
# fidelity (contract §9)
# --------------------------------------------------------------------------

def fidelity(*, pitch_equal: bool = True, rhythm_equal: bool = True,
             key_equal: bool = False, lost: list[str] | None = None,
             measures: list | None = None, octave_shifts: int = 0,
             substitutions: int = 0, bends: int = 0) -> dict:
    """One fidelity record; ``lost`` is shown to the user before export."""
    measures = measures or []
    return {
        "pitch_exact": bool(pitch_equal),
        "rhythm_exact": bool(rhythm_equal),
        "key_preserved": bool(key_equal),
        "lost": list(lost or []),
        "octave_shifts": int(octave_shifts),
        "substitutions": int(substitutions),
        "bends": int(bends),
        "measures_checked": len(measures),
        "measures_ok": sum(1 for m in measures if m.beats > 0),
    }


def timeline(notes: list[Note]) -> list[tuple[float, float, int]]:
    """Merge tied notes into (start, sounded duration, midi) for comparison."""
    merged: list[tuple[float, float, int]] = []
    for note in sorted(notes, key=lambda n: n.start):
        if merged and note.tie_from_prev and merged[-1][2] == note.midi:
            start, duration, midi = merged[-1]
            merged[-1] = (start, _snap(duration + note.duration), midi)
        else:
            merged.append((note.start, note.duration, note.midi))
    return merged


def compare_scores(source: Score, target: Score) -> dict:
    """Fidelity of ``target`` against ``source`` (pitch class + timeline)."""
    src = timeline(source.all_notes())
    dst = timeline(target.all_notes())
    same_count = len(src) == len(dst)
    pitch_ok = same_count and all(a[2] % 12 == b[2] % 12 for a, b in zip(src, dst))
    rhythm_ok = same_count and all(
        abs(a[0] - b[0]) <= 1e-6 and abs(a[1] - b[1]) <= 1e-6
        for a, b in zip(src, dst))
    key_ok = source.fifths == target.fifths and source.mode == target.mode
    lost: list[str] = []
    if not same_count:
        lost.append(f"事件数 {len(src)} → {len(dst)}")
    if not pitch_ok:
        lost.append("音高不完全一致")
    if not rhythm_ok:
        lost.append("时值不完全一致")
    if not key_ok:
        lost.append("调号/调式未保留")
    return fidelity(pitch_equal=pitch_ok, rhythm_equal=rhythm_ok,
                    key_equal=key_ok, lost=lost, measures=target.measures)


# --------------------------------------------------------------------------
# top-level API (contract §3.3)
# --------------------------------------------------------------------------

_FMT_MAP = {"auto": "auto", "number": "number", "jianpu": "number",
            "jianpu-text": "number", "number-text": "number",
            "tab": "auto", "ten-hole": "ten-hole", "chromatic": "chromatic",
            "note-names": "note", "note": "note", "textmarks": "auto",
            "v2": "auto", "dual": "auto"}

_FMT_ALIASES = {"ten-hole": "ten-hole", "chromatic": "chromatic",
                "note": "note-names", "note-names": "note-names"}


def parse_block(text: str, *, fmt: str = "auto") -> ParsedText:
    """Parse a full block (header + rows) into a Score + fidelity."""
    mode = _FMT_MAP.get(fmt, fmt)
    block = split_block(text, allow_number_only=mode in ("number", "auto"))
    header = block.header

    if mode == "number":
        line = block.number_text or block.tab_text
        tokens = tokenize(line, dash_is_hold=True)
        if not tokens:
            raise TextmarkError("数字谱文本为空")
        _apply_meta(tokens, header)
        parsed = _assemble(_linear_items(tokens, None), header=header,
                           fmt="number")
        parsed.score.warnings.extend(block.warnings)
        return parsed

    has_number = block.saw_number_line and bool(block.number_text)
    has_tab = block.saw_tab_line and bool(block.tab_text)
    forced = _FMT_ALIASES.get(mode)

    if has_number and has_tab:
        num_tokens = tokenize(block.number_text, dash_is_hold=True)
        tab_tokens = tokenize(block.tab_text)
        _apply_meta(num_tokens, header)
        _apply_meta(tab_tokens, header)
        _musical(num_tokens)
        align_rows(num_tokens, tab_tokens)  # validate first, build second
        parsed = _assemble(_linear_items(num_tokens, tab_tokens),
                           header=header, fmt="dual", default_kind=forced)
        parsed.score.warnings.extend(block.warnings)
        return parsed

    if has_tab:
        tab_tokens = tokenize(block.tab_text)
        _apply_meta(tab_tokens, header)
        if not _musical(tab_tokens):
            raise TextmarkError("输入为空")
        parsed = _assemble(_linear_items(tab_tokens, None), header=header,
                           fmt="tab-only", default_kind=forced)
        parsed.score.warnings.extend(block.warnings)
        return parsed

    if block.note_text:
        note_tokens = tokenize(block.note_text)
        parsed = _assemble(_linear_items(note_tokens, None), header=header,
                           fmt="tab-only", default_kind="note-names")
        return parsed

    if block.number_text:
        tokens = tokenize(block.number_text, dash_is_hold=True)
        return _assemble(_linear_items(tokens, None), header=header,
                         fmt="number")

    raise TextmarkError("输入为空")


def parse(text: str, fmt: str = "auto") -> Score:
    """``contracts.md`` §3.3: text -> Score (fidelity stored on ``source``)."""
    parsed = parse_block(text, fmt=fmt)
    parsed.score.source = dict(parsed.score.source)
    parsed.score.source["fidelity"] = parsed.fidelity
    return parsed.score


def parse_ex(text: str, fmt: str = "auto") -> ParsedText:
    return parse_block(text, fmt=fmt)


def _header_of(score: Score) -> Header:
    raw = score.source.get("header") if isinstance(score.source, dict) else None
    if isinstance(raw, Header):
        return raw
    return Header(key=fifths_to_key(score.fifths, score.mode), mode=score.mode,
                  meter=score.meter, tempo=score.tempo, present=True)


def format(score: Score, *, target: str = "number", tabs: list[str] | None = None,
           header: Header | None = None, dashes: str = "-",
           with_header: bool = True) -> str:
    """Score -> canonical v2 text (header plus one or two rows)."""
    header = header or _header_of(score)
    tonic = header.tonic_pc()
    numbers, tab_row = _rows_for(score, target=target, tabs=tabs,
                                 tonic=tonic, dashes=dashes)
    lines: list[str] = []
    if with_header:
        lines.append(format_header(header))
    lines.append(f"数字谱：{' '.join(numbers)}")
    if tab_row:
        lines.append(f"口琴指法：{' '.join(tab_row)}")
    return "\n".join(line for line in lines if line)


def _rows_for(score: Score, *, target: str, tabs: list[str] | None,
              tonic: int, dashes: str) -> tuple[list[str], list[str]]:
    notes = sorted(score.voices[0].notes, key=lambda n: n.start) if score.voices else []
    tab_of = {id(note): tab for note, tab in zip(notes, tabs or [])}
    use_tabs = target in ("tab", "canonical") and tabs is not None

    events: list[tuple[float, str, Note]] = [
        (n.start, "n", n) for n in notes] + [
        (r.start, "r", r) for r in score.rests]
    events.sort(key=lambda item: (item[0], item[1] == "n"))

    numbers: list[str] = []
    tab_row: list[str] = []
    index = 0
    measures = score.measures or [Measure(number=0, start=0.0, beats=0.0)]
    for pos, measure in enumerate(measures):
        if measure.barline == "repeat_start":
            numbers.append("|:")
            if use_tabs:
                tab_row.append("|:")
        while index < len(events) and _measure_belongs(events[index][2], measure, measures):
            _, kind, event = events[index]
            index += 1
            suffixes, _ = format_duration(event.duration, dash=dashes)
            if kind == "r":
                for suffix in suffixes:
                    numbers.append("0" + suffix)
                    if use_tabs:
                        tab_row.append("0")
                continue
            number_pitch = number_for_midi(event.midi, tonic)
            tab_pitch = tab_of.get(id(event)) if use_tabs else None
            for suffix in suffixes:
                numbers.append(number_pitch + suffix)
            if use_tabs:
                tab_row.extend([tab_pitch or number_pitch] * len(suffixes))
        last = pos == len(measures) - 1
        if measure.barline == "end":
            numbers.append("||")
            if use_tabs:
                tab_row.append("||")
        elif measure.barline == "repeat_end":
            numbers.append(":|")
            if use_tabs:
                tab_row.append(":|")
        elif not last:
            numbers.append("|")
            if use_tabs:
                tab_row.append("|")
    return numbers, tab_row


def _measure_belongs(event: Note, measure: Measure,
                     measures: list[Measure]) -> bool:
    if event.measure and measure.number:
        return event.measure == measure.number
    return measure.start <= event.start < measure.start + measure.beats + 1e-9


def roundtrip(source, *, fmt: str = "auto") -> dict:
    """Parse -> format -> parse and report the second pass's fidelity."""
    if isinstance(source, str):
        first = parse_block(source, fmt=fmt)
    else:
        first = ParsedText(score=source, header=_header_of(source), fidelity={})
    text = format(first.score)
    second = parse_block(text)
    report = compare_scores(first.score, second.score)
    report["lost"] = list(first.fidelity.get("lost", [])) + list(report["lost"])
    return report


# --------------------------------------------------------------------------
# formatting helpers
# --------------------------------------------------------------------------

def display_width(text: str) -> int:
    """Monospace column width (CJK & full-width chars count 2)."""
    return sum(2 if _is_wide(ch) else 1 for ch in text)


def _is_wide(ch: str) -> bool:
    code = ord(ch)
    return (0x1100 <= code <= 0x115F or 0x2E80 <= code <= 0xA4CF
            or 0xAC00 <= code <= 0xD7A3 or 0xF900 <= code <= 0xFAFF
            or 0xFE30 <= code <= 0xFE4F or 0xFF00 <= code <= 0xFF60
            or 0xFFE0 <= code <= 0xFFE6)


DEFAULT_HEADER = Header()
