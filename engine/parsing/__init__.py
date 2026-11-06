"""Score parsers (MusicXML / MIDI / ABC) and format dispatch."""
from __future__ import annotations

from ..model import EngineError, Score, ERR_FORMAT
from . import musicxml, midi, abc

_TEXT_FORMATS = {"tab", "note-names", "jianpu", "jianpu-text"}
_FMT_ALIASES = {
    "mid": "midi",
    "midi": "midi",
    "xml": "musicxml",
    "musicxml": "musicxml",
    "mxl": "musicxml",
    "abc": "abc",
    "text": "text-auto",
    "text-auto": "text-auto",
    "tab": "tab",
    "note-names": "note-names",
    "jianpu": "jianpu",
    "jianpu-text": "jianpu-text",
}


def detect_format(data: bytes) -> str:
    """Best-effort format detection for ``fmt=auto``."""
    if data[:4] == b"MThd":
        return "midi"
    head = data[:4096].lstrip()
    if head.startswith(b"<?xml") or b"<score-partwise" in head or b"<score-timewise" in head:
        return "musicxml"
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = data.decode("utf-8", "replace")
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if any(ln.startswith(("X:", "K:", "M:", "L:")) for ln in lines[:20]):
        return "abc"
    # Text tab / jianpu / note names: let the text layer decide.
    if any(ch in text for ch in "01234567") or "C4" in text or "b" in text:
        return "text-auto"
    raise EngineError(ERR_FORMAT, "无法自动识别输入格式，请指定 fmt")


def parse_input(data: bytes, fmt: str) -> Score:
    fmt = (fmt or "auto").strip().lower()
    fmt = _FMT_ALIASES.get(fmt, fmt)
    if fmt == "auto":
        fmt = detect_format(data)
    if fmt == "musicxml":
        return musicxml.parse(data)
    if fmt == "midi":
        return midi.parse(data)
    if fmt == "abc":
        return abc.parse(data)
    if fmt == "text-auto":
        return parse_text(data.decode("utf-8", "replace"), "auto")
    if fmt in _TEXT_FORMATS:
        return parse_text(data.decode("utf-8", "replace"), fmt)
    raise EngineError(ERR_FORMAT, f"unknown input format: {fmt}")


def parse_text(text: str, fmt: str = "auto") -> Score:
    """Text inputs (tab / note names / jianpu) via the v2 textmarks grammar.

    Falls back to the v1 parsers for old inputs that the v2 grammar does not
    recognise; the v2 parser is the primary because it preserves rhythm,
    measures and the source header.
    """
    try:
        from ..textmarks import parse as textmarks_parse
        return textmarks_parse(text, fmt)
    except Exception as exc:  # noqa: BLE001 - fallback is intentional
        _ = exc
    if fmt in ("jianpu", "jianpu-text") or _looks_like_jianpu(text):
        from ..jianputext import parse_number_text
        return parse_number_text(text)
    from ..tabparse import parse_tab
    notes = parse_tab(text, "auto" if fmt in ("auto", "text-auto", "tab") else
                      ("note-names" if fmt == "note-names" else "auto"))
    if not notes:
        raise EngineError(ERR_FORMAT, "文本中没有解析到音符")
    from ..model import Voice
    return Score(voices=[Voice("text", notes)])


def _looks_like_jianpu(text: str) -> bool:
    for ln in text.splitlines():
        s = ln.strip()
        if s.startswith(("数字谱", "简谱", "1=", "#harp")):
            return True
    return False
