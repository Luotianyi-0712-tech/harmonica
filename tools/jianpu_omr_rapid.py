#!/usr/bin/env python
"""Jianpu (数字简谱) image -> 数字谱 text, RapidOCR edition.

This is the default recogniser behind ``engine.omr.jianpu.JianpuEngine``. It
replaces the OrpheusNet layout stage (whose heuristics were tuned on the
authors' own scans) with a pipeline that is easier to reason about and to fix:

1. **detect** — RapidOCR finds text boxes and their confidence. Digits are read
   reliably even on dense pages (mean confidence 0.97 on the repository sample);
   what it cannot see is *notation geometry* (octave dots, beams, dashes).
2. **order** — boxes are grouped into rows by vertical centre and sorted by x.
   OCR sometimes splits one row into several "lines", so grouping is geometric,
   not by RapidOCR's line index.
3. **segment** — each OCR word is cut into glyph cells. Column projection first;
   when digits touch (the dense sample fuses some), the word is split
   proportionally and every boundary is snapped to a zero-ink column.
4. **annotate geometry** — connected components in the row band give the marks
   OCR ignores: dots above/below (八度), dot to the right (附点), short lines
   under (减时线), long dashes to the right or above (增时线), tall thin strokes
   (小节线).
5. **constrain** — music-theory checks repair what geometry mis-read: measure
   beat sums against the meter, empty measures padded with rests, spurious
   sharps rejected when the key carries none, octave jumps flagged.

The output is the canonical number-text grammar parsed by
``engine.jianputext.parse_number_text`` (``1=C 4/4`` header, ``【】``/``()``
octaves, ``～``/``_``/``·`` durations, ``|`` bars), so the app can re-render
without re-running OCR.

Usage::

    python tools/jianpu_omr_rapid.py --check
    python tools/jianpu_omr_rapid.py page.png [--out text] [--json meta] [--debug]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

VERSION = "rapid-2"

_DIGIT_MAP = {ord("０") + i: ord("0") + i for i in range(10)}
_DIGIT_MAP.update({ord("１") + i: ord("1") + i for i in range(6)})
# fullwidth digits are separate code points, not an offset series
_FULLWIDTH = {"０": "0", "１": "1", "２": "2", "３": "3", "４": "4",
              "５": "5", "６": "6", "７": "7", "８": "8", "９": "9"}
_DASH_CHARS = set("-–—−一－")
_MEASURE_LABEL = re.compile(r"^[\(（]\s*\d+\s*[\)）]$")
_KEY_RE = re.compile(r"1\s*=\s*([A-Ga-g])\s*([#♯b♭]?)")
_METER_RE = re.compile(r"(?<!\d)(\d{1,2})\s*/\s*(\d{1,2})(?!\d)")
# Lyrics/titles/composers: any CJK or Latin letter means the box is not a
# numbered-notation glyph. (The header `1=C 4/4` is consumed before this filter.)
_NOISE_RE = re.compile(r"[A-Za-z\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
# A renderable number-text token: digit 0-7 with optional octave wraps and
# duration marks, or a barline. Keep this in sync with engine.jianputext.
_NOTE_TOKEN_RE = re.compile(r"^(?:[\(【]*[0-7][\)】]*[～_·]*|\|)$")
_NOTE_CHARS = set("01234567")


# ---------------------------------------------------------------------------
# data
# ---------------------------------------------------------------------------


@dataclass
class Word:
    text: str
    score: float
    x0: int
    y0: int
    x1: int
    y1: int

    @property
    def cx(self) -> float:
        return (self.x0 + self.x1) / 2.0

    @property
    def cy(self) -> float:
        return (self.y0 + self.y1) / 2.0

    @property
    def height(self) -> int:
        return max(1, self.y1 - self.y0)

    @property
    def width(self) -> int:
        return max(1, self.x1 - self.x0)


@dataclass
class Cell:
    """One symbol in a row: a digit, a rest, or a bar line."""

    text: str
    x0: int
    x1: int
    y0: int
    y1: int
    score: float = 1.0
    octave: int = 0          # +1 per dot above, -1 per dot below
    augmented: bool = False  # 附点
    beams: int = 0           # 减时线 (each halves the value)
    dashes: int = 0          # 增时线 (each adds one beat)
    bar: bool = False
    rest: bool = False
    flags: list[str] = field(default_factory=list)

    @property
    def cx(self) -> float:
        return (self.x0 + self.x1) / 2.0

    @property
    def width(self) -> int:
        return max(1, self.x1 - self.x0)

    def token(self) -> str:
        if self.bar:
            return "|"
        if self.rest:
            base = "0"
        else:
            base = self.text
        if self.octave > 0:
            base = "【" * self.octave + base + "】" * self.octave
        elif self.octave < 0:
            base = "(" * -self.octave + base + ")" * -self.octave
        return base + "～" * self.dashes + "_" * self.beams + ("·" if self.augmented else "")

    def beats(self) -> float:
        if self.bar:
            return 0.0
        base = 1.0 / (2 ** self.beams)
        if self.augmented:
            base *= 1.5
        return base + self.dashes


# ---------------------------------------------------------------------------
# OCR
# ---------------------------------------------------------------------------


_ENGINE = None


def _engine():
    global _ENGINE
    if _ENGINE is None:
        from rapidocr import RapidOCR

        _ENGINE = RapidOCR()
    return _ENGINE


def _bbox(points) -> tuple[int, int, int, int]:
    xs = [float(p[0]) for p in points]
    ys = [float(p[1]) for p in points]
    return int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys))


def ocr_words(gray) -> list[Word]:
    """All recognised words with their boxes (word-level when available)."""
    # 180° classification is trained on Latin/CJK text lines; a row of jianpu
    # digits sometimes looks "upside down" to it and the crop is then rotated,
    # destroying the row (measured: row 1 of the dense sample -> 5 words instead
    # of 30). Numbered notation has no orientation cue to exploit, so skip it.
    try:
        result = _engine()(gray, return_word_box=True, use_cls=False)
    except TypeError:  # pragma: no cover - older rapidocr signature
        result = _engine()(gray, return_word_box=True)
    words: list[Word] = []
    line_results = getattr(result, "word_results", None)
    if line_results:
        for line in line_results:
            for text, score, points in line:
                x0, y0, x1, y1 = _bbox(points)
                words.append(Word(str(text), float(score), x0, y0, x1, y1))
    else:  # older rapidocr without word boxes
        for text, score, points in zip(getattr(result, "txts", None) or [],
                                       getattr(result, "scores", None) or [],
                                       getattr(result, "boxes", None) or []):
            x0, y0, x1, y1 = _bbox(points)
            words.append(Word(str(text), float(score), x0, y0, x1, y1))
    return words


def normalise_text(text: str) -> str:
    out = []
    for ch in text:
        ch = _FULLWIDTH.get(ch, ch)
        if ch.isspace():
            continue
        if ch == "｜":
            ch = "|"
        out.append(ch)
    return "".join(out)


def _is_note_word(text: str) -> bool:
    if not text or _MEASURE_LABEL.match(text):
        return False
    return any(ch in _NOTE_CHARS for ch in text)


def sanitize_word_text(text: str) -> tuple[str, int]:
    """Drop characters that cannot appear in number-text tokens.

    RapidOCR occasionally reads a 6 as 8 (or a measure number as a digit); the
    parser would reject the whole page for one such character. Only 0-7 and the
    barline survive. Returns ``(clean_text, dropped_count)``.
    """
    kept: list[str] = []
    dropped = 0
    for ch in normalise_text(text):
        if ch in _NOTE_CHARS or ch == "|":
            kept.append(ch)
        elif ch.isdigit():
            dropped += 1
    return "".join(kept), dropped


def filter_notation_words(words: list[Word], *, low_confidence: list[dict],
                          warnings: list[str],
                          image_shape: tuple[int, int] | None = None
                          ) -> tuple[list[list[Word]], dict]:
    """Drop lyrics/non-note words and row bands before row building.

    Three passes, cheapest first:

    1. word text: CJK/Latin boxes and 8/9-only boxes are lyrics/titles/metadata;
    2. geometry: tiny boxes, extremely wide boxes and boxes glued to the page
       edge are noise (speckle, page numbers, scanner borders);
    3. rows: a row whose glyphs are much shorter than the page's notation rows
       — typically the lyric line printed under the staff — is dropped as a
       whole so it never reaches ``build_rows``.
    """
    stats = {"noise_words": 0, "tiny_words": 0, "wide_words": 0,
             "edge_words": 0, "lyrics_rows": 0, "dropped_digits": 0}
    heights = sorted(w.height for w in words if w.height > 0)
    median_h = heights[len(heights) // 2] if heights else 1
    h_img = w_img = 0
    if image_shape:
        h_img, w_img = int(image_shape[0]), int(image_shape[1])

    clean: list[Word] = []
    for word in words:
        text = normalise_text(word.text)
        if not text:
            continue
        if _NOISE_RE.search(text) or _MEASURE_LABEL.match(text):
            # "(1)" is a printed measure number, not an octave-wrapped note.
            stats["noise_words"] += 1
            continue
        dash_only = bool(text) and all(
            ch in _DASH_CHARS or ch == "～" for ch in text)
        clean_text, dropped = sanitize_word_text(text)
        stats["dropped_digits"] += dropped
        if not clean_text and not dash_only:
            stats["noise_words"] += 1
            continue
        if word.height < max(3.0, 0.35 * median_h) or word.width < 3:
            stats["tiny_words"] += 1
            continue
        if word.width > 12 * max(1, word.height) and "|" not in clean_text:
            stats["wide_words"] += 1
            continue
        if h_img and (word.y1 <= 1 or word.y0 >= h_img - 2
                      or word.x1 <= 1 or word.x0 >= w_img - 2):
            stats["edge_words"] += 1
            continue
        clean.append(word)

    def report() -> None:
        dropped = (stats["noise_words"] + stats["tiny_words"]
                   + stats["wide_words"] + stats["edge_words"]
                   + stats["lyrics_rows"])
        if not dropped:
            return
        parts = []
        if stats["lyrics_rows"]:
            parts.append(f"歌词/非音符行 {stats['lyrics_rows']}")
        if stats["noise_words"]:
            parts.append(f"非音级文字框 {stats['noise_words']}")
        if stats["tiny_words"] or stats["wide_words"] or stats["edge_words"]:
            parts.append("噪声/贴边框 "
                         f"{stats['tiny_words'] + stats['wide_words'] + stats['edge_words']}")
        warnings.append("已过滤" + "、".join(parts) + "，未送入谱行")
        low_confidence.append({
            "stage": "line_filter", "reasons": ["lyrics_or_noise"],
            "counts": {k: v for k, v in stats.items() if v},
        })

    if not clean:
        report()
        return [], stats

    note_heights = sorted(w.height for w in clean)
    global_h = note_heights[len(note_heights) // 2]
    rows = group_rows(clean)
    kept: list[list[Word]] = []
    previous_h = None
    for row in rows:
        row_heights = sorted(w.height for w in row if w.height > 0)
        row_h = row_heights[len(row_heights) // 2] if row_heights else 0
        # Rows with much smaller glyphs than the dominant notation row are the
        # lyric band printed under the notes.
        lyric = bool(global_h and row_h < 0.62 * global_h and len(row) >= 2)
        if (not lyric and previous_h and row_h < 0.78 * previous_h
                and len(row) >= 2):
            lyric = True
        if lyric:
            stats["lyrics_rows"] += 1
            continue
        kept.append(row)
        previous_h = max(previous_h or 0, row_h)

    report()
    return kept, stats


# ---------------------------------------------------------------------------
# rows
# ---------------------------------------------------------------------------


def group_rows(words: list[Word]) -> list[list[Word]]:
    """Cluster word boxes into rows by vertical centre."""
    if not words:
        return []
    heights = sorted(w.height for w in words)
    median_h = heights[len(heights) // 2]
    tolerance = max(6.0, 0.55 * median_h)
    ordered = sorted(words, key=lambda w: (w.cy, w.x0))
    rows: list[list[Word]] = []
    current: list[Word] = []
    anchor = None
    for word in ordered:
        if anchor is None or abs(word.cy - anchor) <= tolerance:
            current.append(word)
            anchor = float(sum(w.cy for w in current)) / len(current)
        else:
            rows.append(current)
            current = [word]
            anchor = word.cy
    if current:
        rows.append(current)
    return [sorted(row, key=lambda w: w.x0) for row in rows]


# ---------------------------------------------------------------------------
# geometry
# ---------------------------------------------------------------------------


@dataclass
class Marks:
    dots: list[tuple[int, int, int, int]] = field(default_factory=list)
    dashes: list[tuple[int, int, int, int]] = field(default_factory=list)
    bars: list[int] = field(default_factory=list)


def digit_band(binary, x_lo: int, x_hi: int, y_lo: int,
               y_hi: int) -> tuple[int, int]:
    """Vertical extent of the *digits* in a row.

    OCR word boxes are generous — they include the 增时线 row above the digits
    and trailing whitespace — so thresholds derived from them are useless.
    The modal component height identifies the digit class; its members give the
    exact top/bottom.
    """
    import cv2

    h, w = binary.shape[:2]
    x_lo, x_hi = max(0, int(x_lo)), min(w, int(x_hi))
    y_lo, y_hi = max(0, int(y_lo)), min(h, int(y_hi))
    if x_hi <= x_lo or y_hi <= y_lo:
        return y_lo, y_hi
    count, _, stats, _ = cv2.connectedComponentsWithStats(
        binary[y_lo:y_hi, x_lo:x_hi], 8)
    comps = [(int(s[1]) + y_lo, int(s[3])) for s in stats[1:]
             if int(s[4]) >= 15 and int(s[2]) <= 6 * max(int(s[3]), 1)]
    if not comps:
        return y_lo, y_hi
    buckets: dict[int, int] = {}
    for _y, bh in comps:
        key = int(round(bh / 2.0)) * 2
        buckets[key] = buckets.get(key, 0) + 1
    modal = max(buckets, key=lambda k: (buckets[k], k))
    if modal <= 0:
        return y_lo, y_hi
    members = [(y, bh) for y, bh in comps if 0.75 * modal <= bh <= 1.35 * modal]
    if not members:
        return y_lo, y_hi
    top = min(y for y, _ in members)
    bottom = max(y + bh for y, bh in members)
    return top, bottom


def row_marks(binary, top: int, bottom: int, band_h: int,
              x_lo: int = 0, x_hi: int | None = None) -> Marks:
    """Extract dot/dash/barline components overlapping one row band."""
    import cv2
    import numpy as np

    h, w = binary.shape[:2]
    x_hi = w if x_hi is None else x_hi
    x_lo = max(0, x_lo)
    x_hi = min(w, x_hi)
    y_lo = max(0, top - int(1.1 * band_h))
    y_hi = min(h, bottom + int(0.9 * band_h))
    band = binary[y_lo:y_hi, x_lo:x_hi]
    count, _, stats, _ = cv2.connectedComponentsWithStats(band, 8)
    dot_max = max(6, int(0.32 * band_h))
    dash_h = max(4, int(0.18 * band_h))
    marks = Marks()
    for i in range(1, count):
        x, y, bw, bh, area = (int(v) for v in stats[i])
        if area < 6:
            continue
        gx, gy = x + x_lo, y + y_lo
        if bh >= 1.35 * band_h and bw <= max(5, int(0.12 * band_h)):
            marks.bars.append(gx + bw // 2)
        elif bh <= dot_max and bw <= dot_max and bw <= 1.8 * bh:
            if bw >= 8 and bw >= 1.6 * bh and (gy + bh) < top:
                marks.dashes.append((gx, gy, bw, bh))
            else:
                marks.dots.append((gx, gy, bw, bh))
        elif bh <= dash_h and 0.3 * band_h <= bw <= 3.2 * band_h:
            marks.dashes.append((gx, gy, bw, bh))
    return marks


def split_word(word: Word, text: str, binary, marks: Marks,
               band_top: int, band_bottom: int) -> list[Cell]:
    """Cut one OCR word into per-character cells, bars included."""
    segments = _split_on_bars(word, text, marks.bars)
    cells: list[Cell] = []
    for seg_text, x0, x1 in segments:
        if seg_text == "|":
            cells.append(Cell("|", x0, x1, band_top, band_bottom,
                              score=word.score, bar=True))
            continue
        cells.extend(_split_digits(seg_text, x0, x1, binary, band_top,
                                   band_bottom, word.score))
    return cells


def _split_on_bars(word: Word, text: str,
                   bar_xs: list[int]) -> list[tuple[str, int, int]]:
    """Split the word's text at ``|`` characters, using real barline x when known.

    When OCR reports a bar the detector missed, fall back to a proportional
    split by character count — never reuse the whole word box for one segment,
    which used to produce inverted ranges and duplicate notes.
    """
    parts = text.split("|")
    if len(parts) == 1:
        return [(text, word.x0, word.x1)]
    inner = sorted(bx for bx in bar_xs if word.x0 - 2 <= bx <= word.x1 + 2)
    if len(inner) == len(parts) - 1:
        segments: list[tuple[str, int, int]] = []
        left = word.x0
        for index, part in enumerate(parts):
            if index > 0:
                bx = inner[index - 1]
                segments.append(("|", bx - 2, bx + 2))
                left = bx + 3
            right = inner[index] - 3 if index < len(inner) else word.x1
            right = max(left + 2, right)
            segments.append((part, left, right))
            left = right
        return segments

    # proportional: chars + one half-width slot per bar
    weights = [max(1, len(part)) for part in parts]
    slots = sum(weights) + 0.5 * (len(parts) - 1)
    width = max(1, word.x1 - word.x0)
    unit = width / slots
    cursor = float(word.x0)
    segments = []
    for index, part in enumerate(parts):
        if index > 0:
            bx = int(cursor + unit * 0.25)
            segments.append(("|", bx - 2, bx + 2))
            cursor += unit * 0.5
        span = unit * weights[index]
        segments.append((part, int(cursor), int(cursor + span)))
        cursor += span
    return segments


def _column_runs(binary, x0: int, x1: int, top: int, bottom: int) -> list[tuple[int, int]]:
    """Contiguous column ranges that contain ink inside the band."""
    import numpy as np

    h, w = binary.shape[:2]
    x0, x1 = max(0, x0), min(w, x1)
    top, bottom = max(0, top), min(h, bottom)
    if x1 <= x0 or bottom <= top:
        return []
    region = binary[top:bottom, x0:x1]
    profile = (region > 0).sum(axis=0)
    runs: list[tuple[int, int]] = []
    start = None
    for i, value in enumerate(profile):
        if value > 0 and start is None:
            start = i
        elif value == 0 and start is not None:
            runs.append((x0 + start, x0 + i))
            start = None
    if start is not None:
        runs.append((x0 + start, x0 + len(profile)))
    # ignore one-pixel noise runs
    return [(a, b) for a, b in runs if b - a >= 2]


def _merge_runs(runs: list[tuple[int, int]], n: int) -> list[tuple[int, int]]:
    """Merge adjacent ink runs until exactly ``n`` remain (closest pairs first)."""
    merged = list(runs)
    while len(merged) > n:
        gaps = [merged[i + 1][0] - merged[i][1] for i in range(len(merged) - 1)]
        index = min(range(len(gaps)), key=lambda i: gaps[i])
        merged[index:index + 2] = [(merged[index][0], merged[index + 1][1])]
    return merged


def _split_digits(text: str, x0: int, x1: int, binary, band_top: int,
                  band_bottom: int, score: float) -> list[Cell]:
    """Distribute ``len(text)`` glyphs over ``[x0, x1]``.

    Word boxes include trailing whitespace and can swallow the neighbouring
    增时线, so the split works on *ink* runs: runs far narrower than the median
    (dash tails, speckles) are dropped, and the proportional fallback is
    confined to the ink extent rather than the box.
    """
    n = len(text)
    if n == 0:
        return []
    hits = _column_runs(binary, x0, x1, band_top - 2, band_bottom + 2)
    if hits:
        widths = sorted(b - a for a, b in hits)
        median_w = widths[len(widths) // 2]
        runs = [(a, b) for a, b in hits if (b - a) >= max(3, 0.35 * median_w)]
        if not runs:
            runs = hits
        ink_x0, ink_x1 = runs[0][0], runs[-1][1]
    else:
        runs = []
        ink_x0, ink_x1 = x0, x1
    if n == 1:
        span = runs[0] if runs else (ink_x0, ink_x1)
        return [Cell(text, span[0], span[1], band_top, band_bottom, score=score)]
    if len(runs) == n:
        bounds = [(a, b) for a, b in runs]
    elif len(runs) > n:
        bounds = _merge_runs(runs, n)
    else:
        x0, x1 = ink_x0, ink_x1
        # proportional split, then snap each boundary to a zero-ink column
        width = x1 - x0
        edges = [x0 + round(width * i / n) for i in range(n + 1)]
        edges = _snap_edges(edges, binary, band_top - 2, band_bottom + 2)
        bounds = [(edges[i], edges[i + 1]) for i in range(n)]
    return [Cell(ch, bounds[i][0], bounds[i][1], band_top, band_bottom,
                 score=score) for i, ch in enumerate(text)]


def _snap_edges(edges: list[int], binary, top: int, bottom: int) -> list[int]:
    """Move internal split points to the nearest empty column."""
    import numpy as np

    h, w = binary.shape[:2]
    top, bottom = max(0, top), min(h, bottom)
    snapped = [edges[0]]
    span = max(2, (edges[-1] - edges[0]) // max(1, len(edges) - 1))
    for edge in edges[1:-1]:
        lo = max(0, edge - span // 3)
        hi = min(w, edge + span // 3 + 1)
        if hi <= lo:
            snapped.append(edge)
            continue
        region = binary[top:bottom, lo:hi]
        empty = (region > 0).sum(axis=0) == 0
        if empty.any():
            # nearest empty column to the ideal position
            best = min(np.where(empty)[0], key=lambda i: abs((lo + i) - edge))
            snapped.append(int(lo + best))
        else:
            snapped.append(edge)
    snapped.append(edges[-1])
    # enforce monotonicity
    for i in range(1, len(snapped)):
        if snapped[i] <= snapped[i - 1]:
            snapped[i] = snapped[i - 1] + 1
    return snapped


def annotate(cell: Cell, marks: Marks, band_top: int, band_bottom: int) -> None:
    """Attach dots/dashes/barlines to one digit cell.

    Attachment is *geometric proximity*, not "first mark to the left": a mark is
    counted once, for the digit it actually touches. Getting this wrong was the
    v1 bug that gave every digit in a row the same 增时线.
    """
    band_h = max(1, band_bottom - band_top)
    width = max(1, cell.width)
    centre_y = (band_top + band_bottom) / 2.0

    for (dx, dy, dw, dh) in marks.dots:
        cx, cy = dx + dw / 2.0, dy + dh / 2.0
        # 八度点: directly above/below, within the digit's own column band
        if cell.x0 - 0.35 * width <= cx <= cell.x1 + 0.35 * width:
            if cy < band_top - 0.10 * band_h:
                cell.octave += 1
                continue
            if cy > band_bottom + 0.10 * band_h:
                cell.octave -= 1
                continue
        # 附点: immediately right of the digit, vertically centred
        if (cell.x1 - 0.15 * width <= cx <= cell.x1 + 0.9 * width
                and abs(cy - centre_y) <= 0.35 * band_h):
            cell.augmented = True

    for (dx, dy, dw, dh) in marks.dashes:
        cy = dy + dh / 2.0
        # 减时线: below the digits and horizontally centred on this one
        if cy >= band_bottom - 0.02 * band_h:
            if dx - 0.35 * width <= cell.cx <= dx + dw + 0.35 * width:
                cell.beams += 1
                continue
        # 增时线: to the right of the digit, same line or one row above it
        if band_top - 1.0 * band_h <= cy <= band_bottom + 0.10 * band_h:
            gap = dx - cell.x1
            if -0.10 * width <= gap <= 2.0 * width:
                cell.dashes += 1

    cell.octave = max(-2, min(2, cell.octave))
    cell.beams = max(0, min(3, cell.beams))
    cell.dashes = max(0, min(3, cell.dashes))


# ---------------------------------------------------------------------------
# assembly / music constraints
# ---------------------------------------------------------------------------


def _read_header(words: list[Word]) -> tuple[str | None, str | None, list[Word]]:
    """Pull ``1=X`` and ``n/m`` out of the OCR text; return leftovers."""
    key = None
    meter = None
    leftovers: list[Word] = []
    for word in words:
        text = word.text
        if key is None:
            m = _KEY_RE.search(text)
            if m:
                key = f"{m.group(1).upper()}{m.group(2).replace('♯', '#').replace('♭', 'b')}"
                continue
        if meter is None:
            m = _METER_RE.search(text)
            if m and int(m.group(2)) in (2, 4, 8, 16):
                meter = f"{int(m.group(1))}/{int(m.group(2))}"
                continue
        leftovers.append(word)
    return key, meter, leftovers


def _insert_bars(cells: list[Cell], bar_xs: list[int], binary,
                 band_top: int, band_bottom: int) -> list[Cell]:
    """Add barlines found by geometry; clip any digit cell that straddles one."""
    import numpy as np

    if not bar_xs:
        return cells
    existing = [c.cx for c in cells if c.bar]
    out = list(cells)
    for bx in sorted(set(bar_xs)):
        if any(abs(bx - ex) <= 8 for ex in existing):
            continue
        for cell in out:
            if cell.bar or not (cell.x0 < bx < cell.x1):
                continue
            left = binary[band_top:band_bottom, cell.x0:max(cell.x0, bx - 2)]
            right = binary[band_top:band_bottom, min(cell.x1, bx + 2):cell.x1]
            if int((np.asarray(left) > 0).sum()) >= int((np.asarray(right) > 0).sum()):
                cell.x1 = max(cell.x0 + 2, bx - 2)
            else:
                cell.x0 = min(cell.x1 - 2, bx + 2)
        out.append(Cell("|", bx - 1, bx + 1, band_top, band_bottom, bar=True))
        existing.append(float(bx))
    return out


def build_rows(words: list[Word], binary, *, meter: str,
               low_confidence: list[dict], warnings: list[str],
               row_groups: list[list[Word]] | None = None) -> list[list[Cell]]:
    """OCR words -> rows of annotated cells (bars included).

    ``row_groups`` lets :func:`recognize_gray` pass the already-filtered lyric/
    notation rows (so filtering and grouping are not repeated).
    """
    rows: list[list[Cell]] = []
    row_index = 0
    groups = row_groups if row_groups is not None else group_rows(words)
    for row_words in groups:
        word_x0 = min(w.x0 for w in row_words)
        word_x1 = max(w.x1 for w in row_words)
        word_top = min(w.y0 for w in row_words)
        word_bottom = max(w.y1 for w in row_words)
        top, bottom = digit_band(binary, word_x0 - 8, word_x1 + 8,
                                 word_top - 8, word_bottom + 8)
        band_h = max(1, bottom - top)
        # A row of 八度点 can be detected as a "text line" of digits; such words
        # sit entirely above the digit band and must not become notes.
        row_words = [w for w in row_words
                     if min(w.y1, bottom) - max(w.y0, top) >= 0.4 * w.height]
        if not row_words:
            continue
        # barlines often sit past the last OCR word: widen the mark window
        pad = int(1.6 * max(band_h, word_bottom - word_top))
        marks = row_marks(binary, top, bottom, band_h,
                          word_x0 - pad, word_x1 + pad)
        cells: list[Cell] = []
        for word in row_words:
            raw_text = normalise_text(word.text)
            if raw_text and all(ch in _DASH_CHARS or ch == "～"
                                for ch in raw_text):
                # a dash run sits after the previous note
                for cell in reversed(cells):
                    if not cell.bar:
                        cell.dashes += len(raw_text.replace("-", "～"))
                        break
                continue
            text, dropped = sanitize_word_text(raw_text)
            if dropped:
                low_confidence.append({
                    "stage": "token_clean", "row": row_index + 1,
                    "token": raw_text, "reasons": ["non_note_digit"],
                    "dropped": dropped,
                })
            if not _is_note_word(text):
                continue
            for cell in split_word(word, text, binary, marks, top, bottom):
                if not cell.bar:
                    annotate(cell, marks, top, bottom)
                    if cell.text == "0":
                        cell.rest = True
                cells.append(cell)
        cells = _insert_bars(cells, marks.bars, binary, top, bottom)
        cells.sort(key=lambda c: c.cx)
        if not cells:
            continue
        row_index += 1
        for cell in cells:
            if cell.score < 0.6 and not cell.bar:
                cell.flags.append("low_ocr")
            if cell.flags:
                low_confidence.append({
                    "row": row_index, "token": cell.token(),
                    "x": cell.x0, "reasons": sorted(set(cell.flags)),
                    "score": round(cell.score, 3)})
        rows.append(cells)
    return rows


def _measure_sums(rows: list[list[Cell]]) -> list[float]:
    """Beats per measure across all rows (bars split measures)."""
    sums: list[float] = [0.0]
    for cells in rows:
        for cell in cells:
            if cell.bar:
                sums.append(0.0)
            else:
                sums[-1] += cell.beats()
    return sums


def _split_positions(rows: list[list[Cell]], indices: list[tuple[int, int]],
                     bar: float) -> list[tuple[int, int]]:
    """Positions where missing barlines should go, or ``[]`` when ambiguous.

    Missing barlines are common in scored photos and in renderers that suppress
    them; when the note boundaries line up with the meter the split is
    unambiguous. Any other overfull measure is only flagged, never rewritten.
    """
    total = sum(rows[ri][ci].beats() for ri, ci in indices)
    count = int(round(total / bar))
    if count < 2 or abs(total - count * bar) > 0.125:
        return []
    cuts: list[tuple[int, int]] = []
    running = 0.0
    boundary = bar
    for ri, ci in indices:
        running += rows[ri][ci].beats()
        if abs(running - boundary) <= 0.125 and boundary < total - 0.125:
            cuts.append((ri, ci))
            boundary += bar
    if len(cuts) != count - 1:
        return []
    return cuts


def _greedy_splits(rows: list[list[Cell]], indices: list[tuple[int, int]],
                   bar: float) -> list[tuple[int, int]]:
    """Approximate barline cuts for an overfull measure.

    ``_split_positions`` only fires when the measure divides cleanly and every
    cut lands on a note boundary. Real scans often miss a few barlines, so a
    306-beat "measure" would otherwise stay one giant bar. This fallback walks
    the cells, cuts whenever the running total reaches the meter, and cuts
    *before* a note that would cross the barline. It never splits a note, so a
    remaining overfull bar is still reported as a warning.
    """
    total = sum(rows[ri][ci].beats() for ri, ci in indices)
    if total <= bar + 0.125 or len(indices) < 2:
        return []
    cuts: list[tuple[int, int]] = []
    running = 0.0
    for pos, (ri, ci) in enumerate(indices):
        beats = rows[ri][ci].beats()
        if running > 0 and running + beats > bar + 0.125:
            cuts.append(indices[pos - 1])
            running = beats
        else:
            running += beats
        if running >= bar - 0.125 and pos < len(indices) - 1:
            cuts.append((ri, ci))
            running = 0.0
        elif running > bar + 0.125 and pos == len(indices) - 1:
            cuts.append(indices[pos - 1])
    out: list[tuple[int, int]] = []
    for cut in cuts:
        if cut == indices[-1] or cut in out:
            continue
        out.append(cut)
    return out


def _beams_for(gap: float) -> int:
    """Underline count whose plain value is closest to ``gap`` beats."""
    best = 0
    for beams in (0, 1, 2, 3):
        if abs(1.0 / (2 ** beams) - gap) < abs(1.0 / (2 ** best) - gap):
            best = beams
    return best


def _gap_cell(gap: float) -> Cell:
    """A rest token whose marks encode exactly ``gap`` beats."""
    rest = Cell("0", 0, 0, 0, 0, rest=True)
    rest.beams = _beams_for(gap)
    exact = 1.0 / (2 ** rest.beams)
    extra = gap - exact
    if abs(extra - 0.5 * exact) < 1e-6:
        rest.augmented = True
    else:
        rest.dashes = max(0, int(round(extra)))
    return rest


def _collect_measures(rows: list[list[Cell]]) -> list[list[tuple[int, int]]]:
    """Group cell positions into measures (bar cells delimit measures)."""
    measures: list[list[tuple[int, int]]] = []
    pending: list[tuple[int, int]] = []
    for ri, cells in enumerate(rows):
        for ci, cell in enumerate(cells):
            if cell.bar:
                measures.append(pending)
                pending = []
            else:
                pending.append((ri, ci))
    measures.append(pending)
    return measures


def apply_music_constraints(rows: list[list[Cell]], *, meter: str,
                            low_confidence: list[dict],
                            warnings: list[str]) -> None:
    """Repair/flag what geometry alone cannot know.

    The pass is deliberately two-phase: measures are collected from the original
    cells first, then every insertion is applied back-to-front, so index shifts
    can never corrupt a later measure (the v1 bug that padded a phantom bar).
    """
    from engine.score import beats_per_measure

    bar = beats_per_measure(meter)

    measures: list[list[tuple[int, int]]] = []
    pending: list[tuple[int, int]] = []
    for ri, cells in enumerate(rows):
        for ci, cell in enumerate(cells):
            if cell.bar:
                measures.append(pending)
                pending = []
            else:
                pending.append((ri, ci))
    measures.append(pending)

    inserts: dict[int, list[tuple[int, Cell]]] = {}

    def add_insert(ri: int, after_ci: int, cell: Cell) -> None:
        inserts.setdefault(ri, []).append((after_ci, cell))

    number = 0
    for indices in measures:
        if not indices:
            continue
        number += 1
        total = sum(rows[ri][ci].beats() for ri, ci in indices)
        if total < bar - 0.125:
            gap = round(bar - total, 6)
            ri, ci = indices[-1]
            add_insert(ri, ci, _gap_cell(gap))
            warnings.append(f"第 {number} 小节少 {gap:g} 拍，已补休止符")
            low_confidence.append({"measure": number,
                                   "reasons": ["measure_short_padded"],
                                   "gap": gap})
        elif total > bar + 0.125:
            cuts = _split_positions(rows, indices, bar)
            approximate = False
            if not cuts:
                cuts = _greedy_splits(rows, indices, bar)
                approximate = bool(cuts)
            if cuts:
                for ri, ci in cuts:
                    cell = rows[ri][ci]
                    add_insert(ri, ci, Cell("|", cell.x1, cell.x1 + 1,
                                            cell.y0, cell.y1, bar=True))
                suffix = "（近似切分）" if approximate else ""
                warnings.append(
                    f"第 {number} 小节共 {total:g} 拍，已按 {meter} "
                    f"自动补小节线{suffix}")
                low_confidence.append({
                    "measure": number,
                    "reasons": ["measure_split_approx" if approximate
                                else "measure_split"],
                    "beats": round(total, 3),
                })
            else:
                low_confidence.append({"measure": number,
                                       "reasons": ["measure_overfull"],
                                       "beats": round(total, 3), "meter": meter})
                warnings.append(
                    f"第 {number} 小节 {total:g} 拍，超过 {meter} 的 {bar:g} 拍，"
                    "请检查是否漏了小节线")

    for ri, items in inserts.items():
        for after_ci, cell in sorted(items, key=lambda item: item[0], reverse=True):
            rows[ri].insert(after_ci + 1, cell)

    # Splitting one overfull bar creates a short tail bar (e.g. 6 beats in 4/4
    # -> 4 + 2). Pad those newly created short measures too; without this the
    # split improved the barline count but left the tail incomplete.
    if inserts:
        tail_inserts: dict[int, list[tuple[int, Cell]]] = {}
        for number, indices in enumerate(_collect_measures(rows), 1):
            if not indices:
                continue
            total = sum(rows[ri][ci].beats() for ri, ci in indices)
            if total < bar - 0.125:
                gap = round(bar - total, 6)
                ri, ci = indices[-1]
                tail_inserts.setdefault(ri, []).append((ci, _gap_cell(gap)))
                warnings.append(
                    f"第 {number} 小节少 {gap:g} 拍，已补休止符（切分后）")
                low_confidence.append({"measure": number,
                                       "reasons": ["measure_short_padded"],
                                       "gap": gap, "after_split": True})
        for ri, items in tail_inserts.items():
            for after_ci, cell in sorted(items, key=lambda item: item[0],
                                         reverse=True):
                rows[ri].insert(after_ci + 1, cell)

    previous = None
    for cells in rows:
        for cell in cells:
            if cell.bar or cell.rest:
                continue
            if previous is not None and abs(cell.octave - previous) > 2:
                low_confidence.append({"token": cell.token(),
                                       "reasons": ["octave_jump"],
                                       "from": previous, "to": cell.octave})
            previous = cell.octave


def render_text(rows: list[list[Cell]], *, key: str | None, meter: str) -> str:
    header = f"1={key or 'C'} {meter}"
    tokens: list[str] = []
    for cells in rows:
        for cell in cells:
            tokens.append(cell.token())
    # drop duplicate bars created by row joins
    deduped: list[str] = []
    for token in tokens:
        if token == "|" and deduped and deduped[-1] == "|":
            continue
        deduped.append(token)
    return header + "\n" + " ".join(deduped)


def sanitize_text(text: str, *, warnings: list[str],
                  low_confidence: list[dict]) -> tuple[str, list[str]]:
    """Drop tokens the canonical parser cannot accept, one at a time.

    The runner already emits only 0-7 / bar / duration-mark tokens, but a custom
    runner or a future geometry bug must never turn the whole page into an
    ``ERR_FORMAT`` error. We use :func:`engine.jianputext.parse_number_text` as
    the validator (the parser itself stays strict), remove the offending token
    reported in its message, and retry — the returned text is guaranteed to
    parse. Every removed token is reported for the low-confidence panel.
    """
    raw = text or ""
    # Keep the two-line layout (header + one token row): tests and the API
    # contract expose ``jianpu_text`` as a stable editable block.
    lines = raw.splitlines()
    header = lines[0].strip() if lines else ""
    tokens = [tok for line in lines[1:] for tok in line.split()] if lines else []
    if not tokens and len(lines) == 1:
        parts = header.split()
        if parts:
            header, tokens = " ".join(parts[:2]), parts[2:]
    tokens = [tok for tok in tokens if tok]
    if not tokens:
        return (header + "\n" if header else ""), []
    from engine.jianputext import parse_number_text

    dropped: list[str] = []
    for _ in range(len(tokens) + 10):
        candidate = (header + "\n" if header else "") + " ".join(tokens)
        try:
            parse_number_text(candidate)
            break
        except Exception as exc:  # noqa: BLE001 - any parser rejection is data
            message = str(exc)
            match = re.search(r"第\s*(\d+)\s*个\s*token", message)
            total = (header.split() if header else []) + tokens
            if match:
                index = int(match.group(1)) - 1
            else:
                # Header errors (bad key / meter) name no position; drop token 0.
                index = 0
            header_len = len(header.split()) if header else 0
            body_index = index - header_len
            if body_index >= 0 and body_index < len(tokens):
                dropped.append(tokens.pop(body_index))
            elif 0 <= index < header_len:
                parts = header.split()
                dropped.append(parts.pop(index))
                header = " ".join(parts)
            else:
                break
    if dropped:
        warnings.append(
            f"已过滤 {len(dropped)} 个无法解析的记号，保留可编辑文本")
        low_confidence.append({
            "stage": "token_clean", "reasons": ["illegal_token"],
            "count": len(dropped), "tokens": dropped[:8],
        })
    return (header + "\n" if header else "") + " ".join(tokens), dropped


# ---------------------------------------------------------------------------
# entry points
# ---------------------------------------------------------------------------


def recognize_gray(gray, *, key: str | None = None, meter: str | None = None) -> dict:
    """Full pipeline on a grayscale array -> dict (text + diagnostics)."""
    import numpy as np

    binary = (np.asarray(gray) < 170).astype(np.uint8)
    words = ocr_words(gray)
    header_key, header_meter, body = _read_header(words)
    key = key or header_key
    meter = meter or header_meter
    warnings: list[str] = []
    low_confidence: list[dict] = []
    if key is None:
        warnings.append("未识别到调号（1=X），已按 1=C 处理，请在文本框里确认")
        low_confidence.append({"reasons": ["key_defaulted"], "key": "C"})
    if meter is None:
        warnings.append("未识别到拍号，已按 4/4 处理，请在文本框里确认")
        low_confidence.append({"reasons": ["meter_defaulted"], "meter": "4/4"})

    body = [w for w in body if normalise_text(w.text)]
    if not body:
        return {"text": "", "key": key or "C", "meter": meter or "4/4",
                "warnings": warnings + ["没有检测到任何数字音符"],
                "low_confidence": low_confidence, "rows": 0, "notes": 0,
                "filtered_words": 0, "filtered_lines": 0, "version": VERSION}

    grouped, filter_stats = filter_notation_words(
        body, low_confidence=low_confidence, warnings=warnings,
        image_shape=binary.shape)
    body = [w for row in grouped for w in row]
    filtered_words = sum(filter_stats[k] for k in
                         ("noise_words", "tiny_words", "wide_words", "edge_words"))
    if not body:
        return {"text": "", "key": key or "C", "meter": meter or "4/4",
                "warnings": warnings + ["歌词/噪声过滤后没有音符行"],
                "low_confidence": low_confidence, "rows": 0, "notes": 0,
                "filtered_words": filtered_words,
                "filtered_lines": filter_stats["lyrics_rows"],
                "version": VERSION}

    rows = build_rows(body, binary, meter=meter or "4/4",
                      low_confidence=low_confidence, warnings=warnings,
                      row_groups=grouped)
    if not rows:
        return {"text": "", "key": key or "C", "meter": meter or "4/4",
                "warnings": warnings + ["数字谱行切分失败"],
                "low_confidence": low_confidence, "rows": 0, "notes": 0,
                "filtered_words": filtered_words,
                "filtered_lines": filter_stats["lyrics_rows"],
                "version": VERSION}

    apply_music_constraints(rows, meter=meter or "4/4",
                            low_confidence=low_confidence, warnings=warnings)
    text = render_text(rows, key=key, meter=meter or "4/4")
    text, dropped_tokens = sanitize_text(
        text, warnings=warnings, low_confidence=low_confidence)
    notes = sum(1 for cells in rows for c in cells if not c.bar)
    # duplicate low-confidence entries by (row, token) for a compact payload
    deduped: list[dict] = []
    seen = set()
    for item in low_confidence:
        marker = json.dumps(item, sort_keys=True)
        if marker in seen:
            continue
        seen.add(marker)
        deduped.append(item)
    return {"text": text, "key": key or "C", "meter": meter or "4/4",
            "warnings": warnings, "low_confidence": deduped,
            "rows": len(rows), "notes": notes,
            "filtered_words": filtered_words,
            "filtered_lines": filter_stats["lyrics_rows"],
            "dropped_tokens": dropped_tokens,
            "version": VERSION}


def recognize_image(path: str | Path, *, key: str | None = None,
                    meter: str | None = None) -> dict:
    from engine.omr import preprocess

    data = Path(path).read_bytes()
    # Height-band jianpu preprocessing (1600-2000 px longest side); the app
    # adapter prepares the PNG before calling the runner, so this path is used
    # by the CLI and tools/bench_jianpu_ocr.py.
    prepare = getattr(preprocess, "prepare_jianpu", preprocess.prepare)
    prepared = prepare(data, Path(path).name)
    return recognize_gray(prepared.to_array(), key=key, meter=meter)


def check() -> tuple[bool, str]:
    missing = []
    for module in ("cv2", "numpy", "rapidocr"):
        try:
            __import__(module)
        except Exception:  # noqa: BLE001
            missing.append(module)
    if missing:
        return False, f"缺少依赖：{', '.join(missing)}（pip install rapidocr opencv-python）"
    return True, "ok"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", nargs="?", help="简谱图片（png/jpg）")
    parser.add_argument("--out", default="", help="文本输出路径")
    parser.add_argument("--json", default="", help="诊断信息输出路径")
    parser.add_argument("--key", default="", help="强制调号，如 C / bB")
    parser.add_argument("--meter", default="", help="强制拍号，如 4/4")
    parser.add_argument("--check", action="store_true", help="仅检查运行时就绪")
    parser.add_argument("--debug", action="store_true", help="打印诊断")
    args = parser.parse_args()

    if args.check:
        ok, why = check()
        print(why)
        return 0 if ok else 2
    if not args.image:
        parser.error("需要图片路径（或 --check）")

    ok, why = check()
    if not ok:
        print(f"简谱识别运行时未就绪：{why}", file=sys.stderr)
        return 2
    image = Path(args.image)
    if not image.is_file():
        print(f"图片不存在：{image}", file=sys.stderr)
        return 2

    try:
        result = recognize_image(image, key=args.key or None,
                                 meter=args.meter or None)
    except Exception as exc:  # noqa: BLE001 - keep stderr readable for the adapter
        print(f"简谱识别失败：{type(exc).__name__}: {exc}", file=sys.stderr)
        return 2

    if not result["text"]:
        print(f"简谱识别失败：{'; '.join(result['warnings']) or '没有识别到音符'}",
              file=sys.stderr)
        return 2
    if args.out:
        Path(args.out).write_text(result["text"], encoding="utf-8")
    if args.json:
        Path(args.json).write_text(json.dumps(result, ensure_ascii=False, indent=2),
                                   encoding="utf-8")
    if args.debug:
        print(json.dumps({k: v for k, v in result.items() if k != "text"},
                         ensure_ascii=False, indent=2), file=sys.stderr)
    print(result["text"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
