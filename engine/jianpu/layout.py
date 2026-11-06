"""A4 jianpu layout: JianpuScore -> page geometry (contracts.md §5).

Coordinates are page pixels at 300 dpi: A4 = 2480 x 3508. The frontend renders
the JSON with ``viewBox="0 0 2480 3508"``; the server renders the same primitives
to PNG/PDF, so preview and export never drift.

The layout is intentionally conservative for P0: equal measure widths per line,
beat-grid note placement, beams per beat group, ties as arcs, tuplet brackets,
CJK header/footer. Repeats/lyrics are P1.
"""
from __future__ import annotations

from dataclasses import asdict

from ..durations import beat_group_index, beat_groups, meter_beats
from .ir import JianpuEvent, JianpuScore

PAGE_W = 2480
PAGE_H = 3508
DPI = 300
MARGIN_L = 236
MARGIN_R = 236
MARGIN_T = 212
MARGIN_B = 212
CONTENT_W = PAGE_W - MARGIN_L - MARGIN_R
HEADER_H = 360
FOOTER_H = 170
ROW_H = 320
DIGIT = 66
SMALL = 26
META = 34

CLASS_DIGIT = "digit"
CLASS_ACC = "acc"
CLASS_REST = "rest"
CLASS_BEAM = "beam"
CLASS_BAR = "barline"
CLASS_TIE = "tie"
CLASS_TUPLET = "tuplet"
CLASS_DOT = "octave"
CLASS_AUG = "aug"
CLASS_DASH = "dash"
CLASS_HEADER = "header"
CLASS_META = "meta"
CLASS_FOOTER = "footer"


def _rows(score: JianpuScore, measures_per_line: int) -> list[list[list[JianpuEvent]]]:
    groups = score.measures()
    if not groups:
        return [[]]
    rows = []
    for i in range(0, len(groups), measures_per_line):
        rows.append(groups[i:i + measures_per_line])
    return rows


def _measure_beats(score: JianpuScore, events: list[JianpuEvent],
                   index: int) -> float:
    if index < len(score.measure_list):
        return max(0.25, score.measure_list[index].beats)
    total = sum(e.beats for e in events)
    return max(0.25, total)


def _text(x: float, y: float, text: str, size: int, cls: str,
          event_index: int | None = None) -> dict:
    item = {"type": "text", "x": round(x, 1), "y": round(y, 1),
            "text": text, "size": size, "class": cls}
    if event_index is not None:
        item["event_index"] = event_index
    return item


def _line(x1: float, y1: float, x2: float, y2: float, cls: str,
          width: float = 3.0) -> dict:
    return {"type": "line", "x1": round(x1, 1), "y1": round(y1, 1),
            "x2": round(x2, 1), "y2": round(y2, 1),
            "class": cls, "width": width}


def _dot(cx: float, cy: float, r: float, cls: str) -> dict:
    return {"type": "dot", "cx": round(cx, 1), "cy": round(cy, 1),
            "r": round(r, 1), "class": cls}


def _arc(x1: float, y1: float, x2: float, y2: float, cls: str) -> dict:
    cx = (x1 + x2) / 2
    cy = min(y1, y2) - 26 - abs(x2 - x1) * 0.06
    return {"type": "arc", "x1": round(x1, 1), "y1": round(y1, 1),
            "x2": round(x2, 1), "y2": round(y2, 1),
            "cx": round(cx, 1), "cy": round(cy, 1), "class": cls}


def _barline(x: float, y1: float, y2: float, style: str = "single") -> dict:
    return {"type": "barline", "x": round(x, 1), "y1": round(y1, 1),
            "y2": round(y2, 1), "style": style}


def _header(score: JianpuScore, page: int, pages: int) -> list[dict]:
    items: list[dict] = []
    y = MARGIN_T
    if score.title:
        items.append(_text(PAGE_W / 2, y + 70, score.title, 58, CLASS_HEADER))
    if score.composer:
        items.append(_text(PAGE_W - MARGIN_R, y + 116, score.composer, 30,
                           CLASS_META))
    meta = "   ".join(x for x in [
        f"1={score.key_label or 'C'}",
        score.meter,
        f"♩={score.tempo}" if score.tempo else "",
    ] if x)
    items.append(_text(MARGIN_L, y + 150, meta, META, CLASS_META))
    if pages > 1:
        items.append(_text(PAGE_W - MARGIN_R, y + 34,
                           f"第 {page} 页 / 共 {pages} 页", 28, CLASS_META))
    return items


def _footer(score: JianpuScore) -> list[dict]:
    y = PAGE_H - MARGIN_B + 40
    text = "口琴谱 · C 调半音阶基准" if score.mode == "major" else "口琴谱"
    items = [_text(MARGIN_L, y, text, 24, CLASS_FOOTER)]
    items.append(_text(PAGE_W - MARGIN_R, y, "口琴谱转换引擎 v2", 24,
                       CLASS_FOOTER))
    return items


def _layout_row(score: JianpuScore, row: list[list[JianpuEvent]],
                row_index: int, row_count: int) -> tuple[list[dict], list[dict]]:
    items: list[dict] = []
    hitboxes: list[dict] = []
    if not row:
        return items, hitboxes
    n = len(row)
    width = CONTENT_W / n
    y = MARGIN_T + HEADER_H + row_index * ROW_H
    for mi, events in enumerate(row):
        x0 = MARGIN_L + mi * width
        beats = _measure_beats(score, events, mi)
        bx = width / beats
        cursor = 0.0
        prev_center: float | None = None
        prev_tie = False
        for e in events:
            ex = x0 + cursor * bx
            center = ex + DIGIT * 0.34
            # accidental
            if e.acc:
                items.append(_text(ex - DIGIT * 0.42, y + DIGIT * 0.34,
                                   e.acc, SMALL, CLASS_ACC, e.event_index))
            # digit
            cls = CLASS_REST if e.is_rest else CLASS_DIGIT
            items.append(_text(ex, y + DIGIT * 0.34, e.degree, DIGIT, cls,
                               e.event_index))
            # augmentation dots
            for k in range(e.dots):
                items.append(_dot(ex + DIGIT * 0.64 + k * 16,
                                  y + DIGIT * 0.18, 5, CLASS_AUG))
            # 增时线
            dx = ex + DIGIT * 0.78 + e.dots * 16
            for _ in range(e.dashes):
                items.append(_line(dx, y + DIGIT * 0.22, dx + 34,
                                   y + DIGIT * 0.22, CLASS_DASH, 4))
                dx += 42
            # 减时线
            for u in range(e.underlines):
                items.append(_line(ex - 4, y + DIGIT * 0.48 + u * 15,
                                   ex + max(28, e.beats * bx) - 4,
                                   y + DIGIT * 0.48 + u * 15,
                                   CLASS_BEAM, 3))
            # octave dots: above for positive, below the beams for negative
            for k in range(abs(e.oct)):
                if e.oct > 0:
                    items.append(_dot(center, y - 22 - k * 17, 5, CLASS_DOT))
                else:
                    items.append(_dot(center,
                                      y + DIGIT * 0.48 + (e.underlines + 1) * 15 + 12 + k * 17,
                                      5, CLASS_DOT))
            # tie arc
            if prev_tie and prev_center is not None:
                items.append(_arc(prev_center, y + 2, center, y + 2, CLASS_TIE))
            # tuplet bracket
            if e.tuplet:
                num, _den = e.tuplet
                items.append({"type": "tuplet", "x": round(ex - 8, 1),
                              "y": round(y - 26, 1), "text": str(num),
                              "width": round(max(40, e.beats * bx), 1)})
            hitboxes.append({"event_index": e.event_index,
                             "x": round(ex - 8, 1), "y": round(y - 30, 1),
                             "w": round(max(46, e.beats * bx), 1), "h": DIGIT + 40})
            prev_center = center
            prev_tie = bool(e.tie_to_next)
            cursor += e.beats
        style = "end" if score.measure_list and mi == len(score.measure_list) - 1 \
            else "single"
        items.append(_barline(x0 + width - 6, y - 34, y + DIGIT + 26, style))
    return items, hitboxes


def layout_all(score: JianpuScore, *, measures_per_line: int = 4) -> list[dict]:
    rows = _rows(score, measures_per_line)
    pages = max(1, (len(rows) + 7) // 8)
    out: list[dict] = []
    for p in range(pages):
        chunk = rows[p * 8:(p + 1) * 8]
        items = _header(score, p + 1, pages)
        hitboxes: list[dict] = []
        for ri, row in enumerate(chunk):
            row_items, row_hits = _layout_row(score, row, ri, len(chunk))
            items.extend(row_items)
            hitboxes.extend(row_hits)
        items.extend(_footer(score))
        out.append({
            "schema": "harp-jianpu-layout/v1",
            "page": {"width": PAGE_W, "height": PAGE_H, "dpi": DPI,
                     "margin": [MARGIN_L, MARGIN_T, MARGIN_R, MARGIN_B]},
            "meta": {"title": score.title, "composer": score.composer,
                     "key_label": f"1={score.key_label or 'C'}",
                     "mode": score.mode, "meter": score.meter,
                     "tempo": score.tempo, "page": p + 1, "pages": pages},
            "items": items,
            "hitboxes": hitboxes,
        })
    return out


def layout(score: JianpuScore, *, page: int = 1,
           measures_per_line: int = 4) -> dict:
    pages = layout_all(score, measures_per_line=measures_per_line)
    return pages[max(0, min(page - 1, len(pages) - 1))]


def to_dict(score: JianpuScore) -> dict:
    return asdict(score)
