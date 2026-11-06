"""Notation-family classification: staff / jianpu / tablature.

Cheap and deterministic (a few dozen milliseconds of OpenCV), so the upload
page never asks the user "这是五线谱还是简谱？". The rule set comes from the
prototype that scored 4/4 on the repository samples:

* find long horizontal runs (staff lines are the only structures that wide);
* group them by vertical position;
* a group of 5 evenly spaced lines is a staff, 4 or 6 lines is a tablature;
* no groups at all, but plenty of small glyphs, is numbered notation (jianpu).

A "group" needs at least two lines to be meaningful; single stray rules (the
decorative border of a cover page) are rejected by the spacing-regularity test.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from . import preprocess

# a group must hold this many lines to be a staff/tab candidate
_STAFF_LINES = 5
_TAB_LINES = (4, 6)
_MIN_LINE_LENGTH_RATIO = 0.10     # of image width
_MAX_LINE_THICKNESS = 6           # px
_REGULARITY = 0.15                # std/mean of line spacing
_MIN_SPACING = 4                  # px between adjacent lines


@dataclass
class LineGroup:
    y: list[int]
    length: int = 0
    regularity: float = 1.0

    @property
    def count(self) -> int:
        return len(self.y)

    @property
    def spacing(self) -> float:
        if len(self.y) < 2:
            return 0.0
        return float(np.median(np.diff(self.y)))


@dataclass
class NotationInfo:
    notation: str                 # staff | jianpu | tab | unknown
    confidence: float = 0.0
    groups: list[int] = field(default_factory=list)      # line count per group
    regular_groups: list[int] = field(default_factory=list)
    glyphs: int = 0
    reason: str = ""

    @property
    def supported(self) -> bool:
        return self.notation in ("staff", "jianpu")

    def to_dict(self) -> dict:
        return {"notation": self.notation, "confidence": round(self.confidence, 3),
                "groups": list(self.groups), "regular_groups": list(self.regular_groups),
                "glyphs": self.glyphs, "reason": self.reason}


def find_line_groups(gray: np.ndarray) -> list[LineGroup]:
    """Detect clusters of long horizontal runs and their spacing quality."""
    import cv2

    if gray.size == 0:
        return []
    h, w = gray.shape[:2]
    binary = (gray < 170).astype(np.uint8)
    # erode+dilate with a long horizontal kernel keeps only runs that width
    kernel_len = max(15, int(w * 0.10))
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (kernel_len, 1))
    horiz = cv2.dilate(cv2.erode(binary, kernel), kernel)

    count, _, stats, _ = cv2.connectedComponentsWithStats(horiz, 8)
    candidates: list[tuple[int, int, int]] = []      # (y, length, thickness)
    for i in range(1, count):
        x, y, bw, bh, _area = stats[i]
        if bw >= _MIN_LINE_LENGTH_RATIO * w and bh <= max(10, 0.02 * h):
            candidates.append((int(y), int(bw), int(bh)))
    if not candidates:
        return []

    candidates.sort(key=lambda item: item[0])
    ys_all = [y for y, _len, _th in candidates]
    # Cluster adjacent staff lines. The threshold must exceed the *intra-staff*
    # line spacing but stay below the gap between systems, so it is derived from
    # the smallest observed spacing rather than from the page height (a small
    # crop would otherwise split every staff into five single-line groups).
    diffs = sorted(b - a for a, b in zip(ys_all, ys_all[1:]) if b - a > 2)
    base_spacing = diffs[max(0, len(diffs) // 4)] if diffs else max(6, h * 0.01)
    gap = max(6, int(min(2.5 * base_spacing, h * 0.25)))

    groups: list[list[tuple[int, int, int]]] = []
    current: list[tuple[int, int, int]] = []
    for item in candidates:
        if not current or item[0] - current[-1][0] <= gap:
            current.append(item)
        else:
            groups.append(current)
            current = [item]
    if current:
        groups.append(current)

    out: list[LineGroup] = []
    for members in groups:
        if len(members) < 2:
            continue
        members.sort(key=lambda item: item[0])
        # One staff line can be split into several runs (a fret number or a lyric
        # knocked a hole in it). Collapse runs sharing the same y band first,
        # otherwise a 6-line tab reports 8-12 "lines" and stops being a 4/6.
        merged: list[tuple[int, int, int]] = []
        for item in members:
            if merged and item[0] - merged[-1][0] <= max(2, int(0.3 * base_spacing)):
                py, plen, pth = merged[-1]
                merged[-1] = (py, max(plen, item[1]), max(pth, item[2]))
            else:
                merged.append(item)
        members = merged
        ys = [y for y, _len, _th in members]
        spacings = np.diff(ys)
        if spacings.size == 0 or float(spacings.mean()) < _MIN_SPACING:
            continue
        # a staff line is thin relative to its own spacing; after upscaling a
        # 3 px line becomes 7 px, so the absolute cap must not be too tight
        median_gap = float(np.median(spacings))
        thin = [m for m in members if m[2] <= max(6, 0.45 * median_gap)]
        if len(thin) < 2:
            continue
        ys = [y for y, _len, _th in thin]
        spacings = np.diff(ys)
        if spacings.size == 0 or float(spacings.mean()) < _MIN_SPACING:
            continue
        regularity = float(spacings.std() / max(spacings.mean(), 1e-6))
        out.append(LineGroup(y=ys, length=max(length for _, length, _ in thin),
                             regularity=round(regularity, 3)))
    return out


def _components(gray: np.ndarray) -> list[tuple[int, int, int, int, int]]:
    import cv2

    binary = (gray < 170).astype(np.uint8)
    count, _, stats, _ = cv2.connectedComponentsWithStats(binary, 8)
    return [tuple(int(v) for v in stats[i]) for i in range(1, count)]


def _glyph_stats(gray: np.ndarray) -> tuple[int, int, int, float]:
    """(digit-like glyphs, barlines inside note rows, rows, height CV).

    The reference glyph height is the **modal** component height, not the page
    height: a tightly cropped single jianpu row and a full page must score the
    same, and dots/speckles must not drag the reference down. Long horizontal
    runs (staff lines) are excluded before the mode is taken.

    ``barlines`` counts only vertical strokes that sit **inside a row of
    glyphs** — the decorative border rules around a book cover look exactly like
    barlines to a naive test, and counting them made covers look like jianpu.
    """
    comps = [c for c in _components(gray) if c[4] >= 15]
    if not comps:
        return 0, 0, 0, 1.0
    candidates = [c for c in comps if c[2] <= 10 * max(c[3], 1)]
    if not candidates:
        return 0, 0, 0, 1.0
    buckets: dict[int, int] = {}
    for _x, _y, _w, bh, _area in candidates:
        key = int(round(bh / 6.0)) * 6
        buckets[key] = buckets.get(key, 0) + 1
    reference = max(buckets, key=lambda k: (buckets[k], k))
    reference = max(reference, 4)

    glyph_boxes: list[tuple[int, int, int, int]] = []
    tall_strokes: list[tuple[int, int, int, int]] = []
    for x, y, bw, bh, _area in comps:
        if bh >= 1.6 * reference and bw <= max(4, 0.12 * reference):
            tall_strokes.append((x, y, bw, bh))
            continue
        if 0.6 * reference <= bh <= 1.6 * reference and bw <= 1.4 * reference:
            glyph_boxes.append((x, y, bw, bh))

    # rows of glyphs, clustered by vertical centre
    rows: list[tuple[float, float]] = []       # (top, bottom)
    if glyph_boxes:
        ordered = sorted(glyph_boxes, key=lambda b: b[1] + b[3] / 2.0)
        current: list[tuple[int, int, int, int]] = []
        for box in ordered:
            centre = box[1] + box[3] / 2.0
            if not current:
                current = [box]
                continue
            prev = current[-1][1] + current[-1][3] / 2.0
            if centre - prev <= max(6.0, 0.6 * reference):
                current.append(box)
            else:
                rows.append((min(b[1] for b in current),
                             max(b[1] + b[3] for b in current)))
                current = [box]
        if current:
            rows.append((min(b[1] for b in current),
                         max(b[1] + b[3] for b in current)))

    barlines = 0
    for _x, y, _bw, bh in tall_strokes:
        for top, bottom in rows:
            overlap = min(bottom, y + bh) - max(top, y)
            if overlap >= 0.5 * min(bh, bottom - top):
                barlines += 1
                break

    heights = np.array([b[3] for b in glyph_boxes], dtype=float)
    if heights.size >= 3 and heights.mean() > 0:
        cv = float(heights.std() / heights.mean())
    else:
        cv = 0.0
    return len(glyph_boxes), barlines, len(rows), round(cv, 3)


def classify(gray: np.ndarray) -> NotationInfo:
    """Classify one preprocessed page."""
    if gray is None or gray.size == 0:
        return NotationInfo("unknown", 0.0, reason="空图")

    groups = find_line_groups(gray)
    counts = [g.count for g in groups]
    regular = [g.count for g in groups
               if g.regularity <= _REGULARITY and g.spacing >= _MIN_SPACING]

    staff_groups = regular.count(_STAFF_LINES)
    tab_groups = sum(1 for c in regular if c in _TAB_LINES)
    glyphs, barlines, rows, height_cv = _glyph_stats(gray)

    ink_ratio = float((gray < 170).mean())

    if staff_groups >= 2:
        return NotationInfo("staff", 0.97, counts, regular, glyphs,
                            reason=f"{staff_groups} 组五线谱（间距规整）")
    if staff_groups == 1:
        # one system only: still a staff page, just a small crop
        confidence = 0.85 if glyphs >= 6 else 0.7
        return NotationInfo("staff", confidence, counts, regular, glyphs,
                            reason="1 组五线谱")
    if tab_groups >= 1:
        return NotationInfo("tab", 0.85, counts, regular, glyphs,
                            reason=f"{tab_groups} 组 4/6 线谱（六线谱/贝斯谱）")
    if glyphs >= 4 and ink_ratio < 0.25:
        # jianpu is sparse: a handful of evenly-sized digits per row, separated
        # by barlines that live *inside* the row. Body text fails all three.
        if barlines >= 1 and glyphs <= 400:
            confidence = 0.9 if barlines >= 3 else 0.8
            return NotationInfo("jianpu", confidence, counts, regular, glyphs,
                                reason=f"无长横线、{glyphs} 个数字形、"
                                       f"{barlines} 条小节线")
        if glyphs <= 60 and height_cv <= 0.12:
            return NotationInfo("jianpu", 0.5, counts, regular, glyphs,
                                reason=f"零星字形、无小节线（{glyphs} 个，疑似单行简谱）")
        return NotationInfo("unknown", min(0.5, 0.25 + 0.25 * (1 - height_cv)),
                            counts, regular, glyphs,
                            reason=f"像文字/封面而不是乐谱（{glyphs} 个字形、"
                                   f"{rows} 行、{barlines} 条行内竖线）")
    if glyphs == 0 and ink_ratio < 0.005:
        return NotationInfo("unknown", 0.0, counts, regular, glyphs, reason="空白页")
    return NotationInfo("unknown", 0.3, counts, regular, glyphs,
                        reason=f"未找到谱线，字形也少（{glyphs}，小节线 {barlines}）")


def classify_bytes(data: bytes, filename: str = "", *, page: int = 1) -> tuple[NotationInfo, preprocess.PreparedImage]:
    """Convenience: bytes -> (classification, prepared page)."""
    prepared = preprocess.prepare(data, filename, page=page)
    return classify(prepared.to_array()), prepared
