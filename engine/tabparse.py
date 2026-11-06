"""Tab text and note-name parser (feature 1 input).

Parses three families of input into a note stream:

1. canonical harmonica tab strings — `4B`, `7D`, `10b-1`, `3d-2`, `7Bs`, `OB4`
   (unchanged since v1);
2. common aliases — `-3b` / `3''` (unchanged);
3. the readable 吹孔位置 form the app itself copies — `6↑`, `6吹`, `3↓弯2`,
   `7↑滑`, `4超`. A copied text-tab block (with 数字谱 / 口琴指法 labels) can be
   pasted back whole: the 口琴指法 line is used, the other label lines are
   ignored, and `0` / `-` / `—` tokens count as one-beat rests.

Note-name text (`C4 D4 E4`) stays supported as before. Rest tokens are skipped
but still advance time. Format version parameter reserved for the standard
format the user may define later.
"""
from __future__ import annotations

import re

from .model import EngineError, Note, Voice, ERR_FORMAT
from .tables import (CHROMATIC_POSITIONS, DIATONIC_BLOW_NOTES, DIATONIC_DRAW_NOTES,
                     DIATONIC_L2, DIATONIC_L3)

_TENHOLE_TAB_TO_MIDI: dict[str, int] = {}
for _i, _p in enumerate(DIATONIC_BLOW_NOTES):
    _TENHOLE_TAB_TO_MIDI.setdefault(f"{_i + 1}b", _p)
for _i, _p in enumerate(DIATONIC_DRAW_NOTES):
    _TENHOLE_TAB_TO_MIDI.setdefault(f"{_i + 1}d", _p)
for _m, _t in {**DIATONIC_L2, **DIATONIC_L3}.items():
    _TENHOLE_TAB_TO_MIDI.setdefault(_t, _m)

_CHROM_TAB_TO_MIDI: dict[str, int] = {t: m for m, t in CHROMATIC_POSITIONS.items()}

_RE_TEN = re.compile(r"^(\d{1,2})([bd])(?:-(\d))?$")
_RE_TEN_OB = re.compile(r"^OB(\d{1,2})$")
_RE_ALIAS_DASH = re.compile(r"^-(\d{1,2})([bd]?)$")
_RE_ALIAS_QUOTE = re.compile(r"^(\d{1,2})('{1,3})$")
_RE_CHROM = re.compile(r"^(\d{1,2})([BD])(s?)$")
_RE_NOTE = re.compile(r"^([A-Ga-g][#b]?)(\d{1})$")
# readable form: `6↑`, `6吹`, `3↓弯2`, `7↑滑`, `5↑超`
_RE_READ = re.compile(r"^(\d{1,2})\s*(↑|↓|吹|吸)\s*(?:(滑)|(超)|弯\s*(\d))?$")
_RE_READ_OB = re.compile(r"^(\d{1,2})\s*超$")
_REST_TOKENS = {"0", "-", "—", "×", "x", "X", "休"}

_NOTE_PC = {"C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4,
            "F": 5, "F#": 6, "Gb": 6, "G": 7, "G#": 8, "Ab": 8, "A": 9,
            "A#": 10, "Bb": 10, "B": 11}

FORMATS = ("auto", "ten-hole", "chromatic", "note-names")

# label lines in a copied text-tab block, e.g. "口琴指法（半音阶）：6↑ 6↑ ..."
_LABEL_RE = re.compile(
    r"^(?P<label>数字谱|简谱|口琴指法|指法|音名谱|tab\s*谱)"
    r"\s*(?:（(?P<kind>[^）]*)）)?\s*[:：]\s*(?P<body>.*)$")
# the block header the app writes: "C（无升降号） · 基准琴：12 孔 C 调半音阶"
_HEADER_RE = re.compile(r"^[A-G][#b]?m?（[^）]*）\s*·")
_KIND_WORDS = (("半音阶", "chromatic"), ("十孔", "ten-hole"), ("复音", "ten-hole"))


def _harp_kind(text: str) -> str | None:
    """First harp-type word found in a pasted block (label or header line)."""
    for word, kind in _KIND_WORDS:
        if word in text:
            return kind
    return None


def _tokens(text: str) -> list[str]:
    return [t for t in re.split(r"[\s|]+", text.strip()) if t]


def _preprocess(text: str) -> tuple[str, str | None]:
    """Split a pasted block into tab tokens + an optional harp-kind hint.

    Label lines are stripped; the 口琴指法 line wins over unlabeled content so a
    whole copied block can be pasted back. The instrument hint comes from the
    label parenthetical or any harp-type word in the block (the header line says
    e.g. "基准琴：12 孔 C 调半音阶"). Blocks whose 数字谱 line is present but
    whose 口琴指法 line is missing raise a helpful error instead of tripping over
    the header line.
    """
    kind = None
    labeled: list[str] = []
    plain: list[str] = []
    saw_number_line = False
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("# ") or line.startswith("##"):
            continue
        if _HEADER_RE.match(line):      # "C（无升降号） · 基准琴：…"
            continue
        m = _LABEL_RE.match(line)
        if m:
            label = m.group("label")
            body = m.group("body").strip()
            kind = kind or _harp_kind(m.group("kind") or "")
            if label in ("口琴指法", "指法"):
                if body:
                    labeled.append(body)
            elif label in ("数字谱", "简谱"):
                saw_number_line = True
            elif label == "音名谱":
                if body:
                    plain.append(body)
            continue
        plain.append(line)
    kind = kind or _harp_kind(text)
    if labeled:
        return " ".join(labeled), kind
    if saw_number_line and not plain:
        raise EngineError(
            ERR_FORMAT,
            "只粘贴了「数字谱」行；请连同「口琴指法」行一起粘贴，或直接粘贴指法")
    return " ".join(plain), kind


def _to_note_name_midi(token: str) -> int | None:
    m = _RE_NOTE.match(token)
    if not m:
        return None
    letter, octv = m.groups()
    pc = _NOTE_PC.get(letter.capitalize() if len(letter) == 1 else letter)
    if pc is None:
        return None
    return 12 * (int(octv) + 1) + pc


def _canonical_ten_hole(token: str) -> str | None:
    m = _RE_TEN.match(token)
    if m:
        hole, breath, bend = m.groups()
        return f"{hole}{breath}{'-' + bend if bend else ''}"
    m = _RE_TEN_OB.match(token)
    if m:
        return f"OB{m.group(1)}"
    m = _RE_ALIAS_DASH.match(token)
    if m:
        # "-Nb" / "-N" mean draw-bend by convention (down bend)
        return f"{m.group(1)}d-1"
    m = _RE_ALIAS_QUOTE.match(token)
    if m:
        return f"{m.group(1)}d-{len(m.group(2))}"
    return None


def _canonical_chromatic(token: str) -> str | None:
    m = _RE_CHROM.match(token)
    if not m:
        return None
    return f"{m.group(1)}{m.group(2)}{'s' if m.group(3) else ''}"


def _readable_kind(token: str) -> str | None:
    """Kind of a readable token: 'chromatic'/'ten-hole', 'position' if plain."""
    if _RE_READ_OB.match(token):
        return "ten-hole"
    m = _RE_READ.match(token)
    if not m:
        return None
    if m.group(3):            # 滑
        return "chromatic"
    if m.group(4) or m.group(5):   # 超 / 弯N
        return "ten-hole"
    return "position"


def _readable_canonical(token: str, kind: str) -> str | None:
    """Readable token -> canonical tab string for the given kind."""
    m = _RE_READ_OB.match(token)
    if m:
        return f"OB{m.group(1)}" if kind == "ten-hole" else None
    m = _RE_READ.match(token)
    if not m:
        return None
    hole, arrow, slide, ob, bend = m.groups()
    blow = arrow in ("↑", "吹")
    if slide:
        return f"{hole}{'B' if blow else 'D'}s" if kind == "chromatic" else None
    if ob:
        return f"OB{hole}" if kind == "ten-hole" else None
    if bend:
        return f"{hole}{'b' if blow else 'd'}-{bend}" if kind == "ten-hole" else None
    if kind == "chromatic":
        return f"{hole}{'B' if blow else 'D'}"
    if kind == "ten-hole":
        return f"{hole}{'b' if blow else 'd'}"
    return None


def _classify(token: str) -> str | None:
    """Format of one token: ten-hole / chromatic / note-names / position / None."""
    if token in _REST_TOKENS:
        return "position"      # rests carry no format information
    kind = _readable_kind(token)
    if kind:
        return kind
    canon = _canonical_ten_hole(token)
    if canon is not None and canon in _TENHOLE_TAB_TO_MIDI:
        return "ten-hole"
    canon = _canonical_chromatic(token)
    if canon is not None and canon in _CHROM_TAB_TO_MIDI:
        return "chromatic"
    if _to_note_name_midi(token) is not None:
        return "note-names"
    return None


def _resolve(token: str, kind: str) -> int | None:
    if kind == "ten-hole":
        canon = _canonical_ten_hole(token) or _readable_canonical(token, kind)
        return _TENHOLE_TAB_TO_MIDI.get(canon) if canon else None
    if kind == "chromatic":
        canon = _canonical_chromatic(token) or _readable_canonical(token, kind)
        return _CHROM_TAB_TO_MIDI.get(canon) if canon else None
    return _to_note_name_midi(token)


def parse_tab(text: str, fmt: str = "auto", format_version: str = "1") -> list[Note]:
    """Parse tab or note-name text into a note stream (1 beat per note).

    fmt: auto | ten-hole | chromatic | note-names. `auto` uses the token kinds;
    plain readable arrows (`6↑`) without any other clue default to the 12-hole
    C chromatic harmonica. format_version is reserved for the standard tab
    format the user will define later.
    """
    if fmt not in FORMATS:
        raise EngineError(ERR_FORMAT, f"unknown tab format: {fmt}")
    cleaned, hint = _preprocess(text)
    toks = _tokens(cleaned)
    if not toks:
        raise EngineError(ERR_FORMAT, "输入为空")
    if "?" in toks:
        raise EngineError(
            ERR_FORMAT,
            "文本里的「?」表示未解决的音（改音/缺音未处理），请先在复核面板处理后导出")

    if fmt == "auto":
        kinds = [_classify(t) for t in toks]
        bad = next((t for t, k in zip(toks, kinds) if k is None), None)
        if bad is not None:
            raise EngineError(
                ERR_FORMAT,
                f"无法识别的记号 '{bad}'（第 {toks.index(bad) + 1} 个 token）")
        marked = {k for k in kinds if k != "position"}
        if len(marked) > 1:
            raise EngineError(ERR_FORMAT, "混合了多种记法，请选择输入格式")
        if marked:
            kind = marked.pop()
        elif hint:
            kind = hint
        else:
            kind = "chromatic"
    else:
        kind = "note-names" if fmt == "note-names" else fmt

    notes = []
    pos = 0.0
    for i, t in enumerate(toks):
        if t in _REST_TOKENS:
            pos += 1.0
            continue
        midi = _resolve(t, kind)
        if midi is None:
            raise EngineError(
                ERR_FORMAT,
                f"无法识别的记号 '{t}'（第 {i + 1} 个 token）")
        notes.append(Note(midi=midi, start=pos, duration=1.0, measure=int(pos // 4) + 1))
        pos += 1.0
    return notes


def tab_text_to_voice(text: str, fmt: str = "auto") -> Voice:
    return Voice("tab", parse_tab(text, fmt))
