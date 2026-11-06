"""A4 jianpu layout: JianpuScore -> page geometry (contracts.md §5).

Coordinates are page pixels at 300 dpi: A4 = 2480 x 3508. The frontend renders
the JSON with ``viewBox="0 0 2480 3508"``; the server renders the same primitives
to PNG/PDF, so preview and export never drift.

Rows are packed by **natural measure width** (note count + duration), not a fixed
4 measures/line: dense 16th-note bars get fewer measures per line so digits never
overlap. This is the P0 readability rule.
"""
from __future__ import annotations

from dataclasses import asdict

from ..durations import beat_group_index
from .ir import JianpuEvent, JianpuScore

PAGE_W = 2480
PAGE_H = 3508
DPI = 300
MARGIN_L = 236
MARGIN_R = 236
MARGIN_T = 212
MARGIN_B = 212
CONTENT_W = PAGE_W - MARGIN_L - MARGIN_R
HEADER_H = 340
FOOTER_H = 170
ROW_H = 330
ROWS_PER_PAGE = 8
DIGIT = 64
SMALL = 26
META = 34
MIN_NOTE_ADVANCE = 62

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


def _advance(e: JianpuEvent) -> float:
    """Horizontal footprint: enough for the digit, marks and a little air."""
    base = max(MIN_NOTE_ADVANCE, float(e.beats) * 90.0)
    extra = e.dashes * 38.0 + e.dots * 14.0 + (12.0 if e.acc else 0.0)
    return base + extra


def _measure_width(events: list[JianpuEvent]) -> float:
    return sum(_advance(e) for e in events) + 30.0


def _pack_rows(score: JianpuScore) -> list[list[tuple[list[JianpuEvent], float]]]:
    rows: list[list[tuple[list[JianpuEvent], float]]] = []
    current: list[tuple[list[JianpuEvent], float]] = []
    used = 0.0
    for group in score.measures():
        w = _measure_width(group)
        if current and used + w > CONTENT_W:
            rows.append(current)
            current, used = [], 0.0
        current.append((group, w))
        used += w
    if current:
        rows.append(current)
    return rows or [[([], CONTENT_W)]]


def _text(x: float, y: float, text: str, size: int, cls: str,
          event_index: int | None = None, align: str = "start") -> dict:
    item = {"type": "text", "x": round(x, 1), "y": round(y, 1),
            "text": text, "size": size, "class": cls,
            "align": align, "anchor": align}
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


def format_key_label(score_or_key, mode: str | None = None) -> str:
    """Canonical jianpu key label: ``1=C`` (or ``1=bB``), never a minor name.

    ``score.key_label`` is already the relative-major key name for minor keys, so
    this is mostly a formatting helper for callers that need the header token.
    """
    if isinstance(score_or_key, JianpuScore):
        key = score_or_key.key_label or "C"
    else:
        key = str(score_or_key or "C")
    return f"1={key}"


def _header(score: JianpuScore, page: int, pages: int) -> list[dict]:
    items: list[dict] = []
    y = MARGIN_T
    if score.title:
        n = len(score.title)
        size = 84 if n <= 18 else (64 if n <= 30 else 52)
        items.append(_text(PAGE_W / 2, y + 132, score.title, size, CLASS_HEADER,
                           align="middle"))
    if score.composer:
        items.append(_text(PAGE_W - MARGIN_R, y + 180, score.composer, 34,
                           CLASS_META, align="end"))
    meta = "   ".join(x for x in [
        f"1={score.key_label or 'C'}",
        score.meter,
        f"速度 {score.tempo}" if score.tempo else "",
    ] if x)
    items.append(_text(MARGIN_L, y + 214, meta, 40, CLASS_META))
    items.append(_text(PAGE_W - MARGIN_R, y + 26,
                       f"第 {page} 页 / 共 {pages} 页", 28, CLASS_META,
                       align="end"))
    return items


def _footer(score: JianpuScore) -> list[dict]:
    y = PAGE_H - MARGIN_B + 40
    text = "口琴谱 · C 调半音阶基准"
    items = [_text(MARGIN_L, y, text, 24, CLASS_FOOTER)]
    items.append(_text(PAGE_W - MARGIN_R, y, "口琴谱转换引擎 v2", 24,
                       CLASS_FOOTER, align="end"))
    return items


def _layout_row(score: JianpuScore, row: list[tuple[list[JianpuEvent], float]],
                row_index: int, has_next_row: bool = False
                ) -> tuple[list[dict], list[dict]]:
    items: list[dict] = []
    hitboxes: list[dict] = []
    if not row:
        return items, hitboxes
    y = MARGIN_T + HEADER_H + row_index * ROW_H
    x0 = MARGIN_L
    all_measures = score.measure_list
    natural = sum(width for _events, width in row)
    scale = min(1.45, CONTENT_W / natural) if natural > 0 else 1.0
    prev_center: float | None = None
    prev_tie = False
    for events, width in row:
        width = width * scale
        x_cursor = x0
        tuplet_until = -1
        for idx, e in enumerate(events):
            adv = _advance(e) * scale
            ex = x_cursor
            center = ex + DIGIT * 0.35
            if e.acc:
                items.append(_text(ex - DIGIT * 0.40, y + DIGIT * 0.34,
                                   e.acc, SMALL, CLASS_ACC, e.event_index))
            cls = CLASS_REST if e.is_rest else CLASS_DIGIT
            items.append(_text(ex, y + DIGIT * 0.34, e.degree, DIGIT, cls,
                               e.event_index))
            for k in range(e.dots):
                items.append(_dot(ex + DIGIT * 0.64 + k * 16,
                                  y + DIGIT * 0.18, 5, CLASS_AUG))
            dx = ex + DIGIT * 0.78 + e.dots * 16
            for _ in range(e.dashes):
                items.append(_line(dx, y + DIGIT * 0.22, dx + 32,
                                   y + DIGIT * 0.22, CLASS_DASH, 4))
                dx += 40
            # Underlines span most of the note's slot; shared beams are drawn
            # per note by beat group and stay inside the slot.
            for u in range(e.underlines):
                items.append(_line(ex - 2, y + DIGIT * 0.48 + u * 15,
                                   ex + max(40, adv * 0.82) - 4,
                                   y + DIGIT * 0.48 + u * 15,
                                   CLASS_BEAM, 3))
            for k in range(abs(e.oct)):
                if e.oct > 0:
                    items.append(_dot(center, y - 22 - k * 17, 5, CLASS_DOT))
                else:
                    items.append(_dot(center,
                                      y + DIGIT * 0.48 + (e.underlines + 1) * 15 + 12 + k * 17,
                                      5, CLASS_DOT))
            if prev_tie and prev_center is not None:
                items.append(_arc(prev_center, y + 2, center, y + 2, CLASS_TIE))
            elif e.tie_from_prev:
                # start-of-line continuation: flat line from the left margin
                items.append(_line(MARGIN_L - 28, y + 2, center, y + 2,
                                   CLASS_TIE, 2.5))
            if e.tuplet and idx > tuplet_until:
                num, _den = e.tuplet
                j = idx
                while (j < len(events) and j < idx + num
                       and events[j].tuplet == e.tuplet
                       and events[j].measure == e.measure):
                    j += 1
                span = sum(_advance(events[k]) for k in range(idx, j)) * 0.82
                items.append({"type": "tuplet", "x": round(ex - 8, 1),
                              "y": round(y - 68, 1), "text": str(num),
                              "width": round(max(40, span), 1)})
                tuplet_until = j - 1
            hitboxes.append({"event_index": e.event_index,
                             "x": round(ex - 6, 1), "y": round(y - 30, 1),
                             "w": round(max(44, adv - 4), 1), "h": DIGIT + 40})
            prev_center = center
            prev_tie = bool(e.tie_to_next)
            x_cursor += adv
        style = "single"
        if events:
            style = getattr(events[-1], "barline", "") or "single"
        if style == "single" and all_measures and events:
            if events[0].measure == all_measures[-1].number:
                style = "end"
        items.append(_barline(x0 + width - 6, y - 34, y + DIGIT + 26, style))
        x0 += width
    if prev_tie and prev_center is not None and has_next_row:
        # Cross-line tie: flat continuation to the right margin; the next row
        # draws the matching left-margin stub for the tied-in note.
        items.append(_line(prev_center, y + 2, MARGIN_L + CONTENT_W, y + 2,
                           CLASS_TIE, 2.5))
    return items, hitboxes


def layout_all(score: JianpuScore, *, measures_per_line: int = 0) -> list[dict]:
    rows = _pack_rows(score)
    pages = max(1, (len(rows) + ROWS_PER_PAGE - 1) // ROWS_PER_PAGE)
    out: list[dict] = []
    for p in range(pages):
        chunk = rows[p * ROWS_PER_PAGE:(p + 1) * ROWS_PER_PAGE]
        items = _header(score, p + 1, pages)
        hitboxes: list[dict] = []
        for ri, row in enumerate(chunk):
            has_next = (ri < len(chunk) - 1) or (p < pages - 1)
            row_items, row_hits = _layout_row(score, row, ri, has_next)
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
           measures_per_line: int = 0) -> dict:
    pages = layout_all(score)
    return pages[max(0, min(page - 1, len(pages) - 1))]


def to_dict(score: JianpuScore) -> dict:
    return asdict(score)
