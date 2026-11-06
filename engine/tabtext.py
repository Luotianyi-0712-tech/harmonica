"""Unified text-tab block (数字谱 row + 口琴指法 row).

One formatter shared by the conversion pages, the OMR text block and the
copy-to-clipboard export, so 页面显示 / 复制 / OMR 文本永远一致:

    C（无升降号） · 基准琴：12 孔 C 调半音阶
    数字谱：  5_ 5_ 6  5 | 【1】～ 7_ 6_ 5_
    口琴指法：6↑ 6↑ 7↓ 6↑ | 8↓    7↓ 6↓ 6↑

Columns align per note (display-width aware, so CJK brackets 【】 count as two
cells). `|` marks measure boundaries and is also a valid input separator, so a
copied block can be pasted back (see `engine.tabparse`).
"""
from __future__ import annotations

LABEL_NUMBERS = "数字谱"
LABEL_TAB = "口琴指法"

# backend name -> parenthetical hint in the 口琴指法 label. The hint makes the
# block self-describing: plain `6↑` is ambiguous between ten-hole and
# chromatic layouts, so the copied text carries the instrument it came from.
_HARP_LABELS = {"chromatic": "半音阶", "diatonic": "十孔", "tremolo": "复音"}

_HEADER_SEP = " · "


def format_tab_block(*, numbers: list[str], tabs: list[str],
                     number_measures: list[int] | None = None,
                     tab_measures: list[int] | None = None,
                     key_label: str = "", harp_note: str = "",
                     meta: str = "", kind: str = "") -> str:
    """Render the unified block; header pieces are omitted when empty."""
    num_cols = _columns(numbers, number_measures)
    tab_cols = _columns(tabs, tab_measures)
    widths = _widths(num_cols, tab_cols)
    tab_label = LABEL_TAB + (f"（{_HARP_LABELS[kind]}）" if kind in _HARP_LABELS else "")
    label_width = max(display_width(f"{LABEL_NUMBERS}："),
                      display_width(f"{tab_label}："))
    header = _HEADER_SEP.join(p for p in (key_label, harp_note, meta) if p)
    lines = []
    if header:
        lines.append(header)
    lines.append(_row(LABEL_NUMBERS, num_cols, widths, label_width))
    lines.append(_row(tab_label, tab_cols, widths, label_width))
    return "\n".join(lines)


def _columns(tokens: list[str], measures: list[int] | None) -> list[str]:
    cols: list[str] = []
    prev: int | None = None
    for i, tok in enumerate(tokens):
        measure = measures[i] if measures and i < len(measures) else prev
        if prev is not None and measure is not None and measure != prev:
            cols.append("|")
        cols.append(tok if tok else "?")
        prev = measure
    return cols


def _widths(a: list[str], b: list[str]) -> list[int]:
    out = []
    for i in range(max(len(a), len(b))):
        w = 0
        if i < len(a):
            w = max(w, display_width(a[i]))
        if i < len(b):
            w = max(w, display_width(b[i]))
        out.append(w)
    return out


def _row(label: str, cols: list[str], widths: list[int],
         label_width: int | None = None) -> str:
    if label_width is None:
        label_width = display_width(f"{label}：")
    head = label + "：" + " " * max(0, label_width - display_width(f"{label}："))
    cells = []
    for i, col in enumerate(cols):
        w = widths[i] if i < len(widths) else display_width(col)
        cells.append(col + " " * max(0, w - display_width(col)))
    return f"{head} " + " ".join(cells)


def display_width(s: str) -> int:
    """Approximate terminal/monospace width (CJK & full-width chars count 2)."""
    return sum(2 if _is_wide(ch) else 1 for ch in s)


def _is_wide(ch: str) -> bool:
    code = ord(ch)
    return (0x1100 <= code <= 0x115F or 0x2E80 <= code <= 0xA4CF
            or 0xAC00 <= code <= 0xD7A3 or 0xF900 <= code <= 0xFAFF
            or 0xFE30 <= code <= 0xFE4F or 0xFF00 <= code <= 0xFF60
            or 0xFFE0 <= code <= 0xFFE6)
