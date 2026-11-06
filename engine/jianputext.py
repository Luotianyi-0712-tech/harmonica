"""Numbered-notation (数字谱) text: parse tokens back into a Score, and format
jianpu IR events into tokens.

Grammar (matches `engine.numbertab` / `engine.tabtext` output, so a copied
text-tab block can be pasted back):

- optional key header: `1=C`, `1=bB`（也接受 ♭/♯）；optional meter `4/4`
- note token: `[#|b|♮]?` digit `1`..`7`; `0` = rest
- octave wrap: `(1)` / `((1))` 低八度，`【1】` / `【【1】】` 高八度
- duration marks: `～` 每延长一拍，`_` 每减半（八分=1 个、十六分=2 个），
  `·` 附点；`value = base + ties`，base = (1/2^underlines) * (2 - 2^-dots)
- bar line `|` separates measures; a lone `-` extends the previous note 1 beat

The octave reference matches the app's 数字谱 convention (`engine.numbertab`:
degree 1 plain = octave 5, i.e. midi 72 + tonic_pc).
"""
from __future__ import annotations

import re

from .model import EngineError, Note, Score, Voice, ERR_FORMAT
from .tables import KEY_NAMES

_NOTE_RE = re.compile(
    r"^(?P<open>[\(【]*)(?P<acc>[#b♮]?)(?P<digit>[0-7])(?P<close>[\)】]*)"
    r"(?P<marks>[～_·]*)$")
# also accept the accidental before the octave wrap: `b(2)` as well as `(b2)`
_NOTE_RE_OUTER = re.compile(
    r"^(?P<acc>[#b♮]?)(?P<open>[\(【]*)(?P<digit>[0-7])(?P<close>[\)】]*)"
    r"(?P<marks>[～_·]*)$")
_METER_RE = re.compile(r"^(\d{1,2})/(\d{1,2})$")
_KEY_RE = re.compile(r"^1\s*=\s*(?P<key>[^\s]+)$")

_MAJOR = {1: 0, 2: 2, 3: 4, 4: 5, 5: 7, 6: 9, 7: 11}

_KEY_FIFTHS = {name: fifths for fifths, name in KEY_NAMES.items()}


def parse_number_text(text: str) -> Score:
    """Parse a 数字谱 text into a :class:`~engine.model.Score` (single voice).

    Unknown tokens raise ``ERR_FORMAT`` with the token position — never guess.
    """
    fifths: int | None = None
    meter: str | None = None
    notes: list[Note] = []
    pos = 0.0
    measure = 1

    for index, raw in enumerate(text.split()):
        tok = raw.strip()
        if not tok or tok == "|":
            if tok == "|":
                measure += 1
            continue
        if tok in ("-", "—"):
            if not notes:
                raise EngineError(ERR_FORMAT,
                                  f"延音线 '{tok}' 出现在第 {index + 1} 个 token，前面没有音")
            notes[-1].duration += 1.0
            pos += 1.0
            continue
        m = _KEY_RE.match(tok)
        if m:
            fifths = _key_fifths(m.group("key"))
            continue
        m = _METER_RE.match(tok)
        if m:
            meter = tok
            continue
        m = _NOTE_RE.match(tok) or _NOTE_RE_OUTER.match(tok)
        if not m:
            raise EngineError(ERR_FORMAT,
                              f"无法识别的记号 '{tok}'（第 {index + 1} 个 token）")
        open_, close = m.group("open"), m.group("close")
        mismatched = len(open_) != len(close) \
            or open_.replace("(", "").replace("【", "") or close.strip(")】") \
            or bool(open_) and bool(close) and (open_[0] == "(") != (close[0] == ")")
        if mismatched:
            raise EngineError(ERR_FORMAT,
                              f"八度括号不匹配：'{tok}'（第 {index + 1} 个 token）")
        beats = _marks_to_beats(m.group("marks"))
        digit = int(m.group("digit"))
        if digit == 0:
            pos += beats
            continue
        layers = len(open_) if open_.startswith("【") else -len(open_)
        tonic_pc = _tonic_pc(fifths or 0)
        acc_shift = {"": 0, "#": 1, "b": -1, "♮": 0}[m.group("acc")]
        offset = _MAJOR[digit] + acc_shift
        midi = 72 + ((tonic_pc + offset) % 12) + 12 * layers
        notes.append(Note(midi=midi, start=pos, duration=beats, measure=measure))
        pos += beats

    score = Score(fifths=fifths or 0, meter=meter or "4/4",
                  voices=[Voice("数字谱", notes)])
    if not notes:
        score.warnings.append("数字谱文本中没有解析到音符")
    return score


def event_token(e) -> str:
    """One jianpu IR event -> number-text token (no bare '-' holds: skipped)."""
    token = f"{e.acc}{e.degree}"
    if e.oct > 0:
        token = "【" * e.oct + token + "】" * e.oct
    elif e.oct < 0:
        token = "(" * (-e.oct) + token + ")" * (-e.oct)
    return token + "～" * e.dashes + "_" * e.underlines + "·" * e.dots


def tokens_from_events(events) -> tuple[list[str], list[int]]:
    """Format jianpu IR events into (tokens, measures) for the text block."""
    tokens: list[str] = []
    measures: list[int] = []
    for e in events:
        if e.is_hold:
            continue
        tokens.append(event_token(e))
        measures.append(e.measure)
    return tokens, measures


def _marks_to_beats(marks: str) -> float:
    ties = marks.count("～")
    underlines = marks.count("_")
    dots = marks.count("·")
    base = (1.0 / (2 ** underlines)) * (2 - 0.5 ** dots) if dots else \
        (1.0 / (2 ** underlines))
    return base + ties


def _key_fifths(name: str) -> int:
    norm = name.strip().replace("♭", "b").replace("♯", "#")
    if norm[:1] == "b" and len(norm) > 1:
        norm = norm[1:].upper() + "b"
    elif norm[:1] == "#" and len(norm) > 1:
        norm = norm[1:].upper() + "#"
    else:
        norm = norm[:1].upper() + norm[1:]
    if norm not in _KEY_FIFTHS:
        raise EngineError(ERR_FORMAT, f"不认识的调号：{name}")
    return _KEY_FIFTHS[norm]


def _tonic_pc(fifths: int) -> int:
    from .transpose import tonic_pc
    return tonic_pc(fifths, "major")
