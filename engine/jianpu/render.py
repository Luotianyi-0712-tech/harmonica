"""SVG renderer for the jianpu IR.

Pure-Python, dependency-free: returns an SVG string. The web frontend previews it
inline and converts it to PNG via canvas; the backend serves it as a downloadable
``.svg``. No font files are required on the server — digits and marks are vector
shapes plus ``<text>`` glyphs.

Layout: left-to-right, one line per row of measures. Each measure keeps its
internal beat spacing; a barline is drawn at every measure boundary and the
measure number is printed above the first measure of each row.
"""
from __future__ import annotations

from xml.sax.saxutils import escape

from .ir import JianpuEvent, JianpuScore

# --- tunable metrics (SVG user units) -------------------------------------
COL = 46            # nominal advance per beat-quarter
ROW_H = 120         # vertical distance between lines
PAD_X = 60
PAD_Y = 110
DIGIT_SIZE = 34
SUB_SIZE = 22


def _digit(e: JianpuEvent) -> str:
    return e.degree


def to_svg(score: JianpuScore, *, measures_per_line: int = 4) -> str:
    """Render a :class:`JianpuScore` to a standalone SVG document string."""
    measures = score.measures()
    if not measures:
        return _wrap_svg(200, 120, [], score)

    # compute per-measure widths (sum of beat advances, min one column)
    widths = [max(COL, sum(_advance(e) for e in m)) for m in measures]

    rows: list[tuple[int, int]] = []  # (start_measure_idx, end_measure_idx)
    idx = 0
    while idx < len(measures):
        rows.append((idx, min(idx + measures_per_line, len(measures))))
        idx += measures_per_line

    width = PAD_X * 2 + max(
        sum(widths[a:b]) for a, b in rows) if rows else 200
    height = PAD_Y + ROW_H * len(rows) + 30

    body: list[str] = []
    for r, (a, b) in enumerate(rows):
        y = PAD_Y + r * ROW_H
        x = PAD_X
        # measure number at row start
        body.append(_text(x - 34, y - 34, f"({measures[a][0].measure or a + 1})",
                          size=18, cls="mnum"))
        for mi in range(a, b):
            m = measures[mi]
            cx = x
            # group running beat offsets for beam continuity
            for i, e in enumerate(m):
                _draw_event(body, cx, y, e, m, i)
                cx += _advance(e)
            # barline
            body.append(_line(x + widths[mi] - 6, y - 40, x + widths[mi] - 6, y + 22,
                              cls="bar"))
            x += widths[mi]
    return _wrap_svg(width, height, body, score)


def _advance(e: JianpuEvent) -> float:
    """Horizontal footprint of an event."""
    base = COL * max(1.0, e.beats) * 0.62
    extra = 16 * (e.dashes + e.dots) + 14 * max(0, e.oct) + 16 * (1 if e.acc else 0)
    return base + extra


def _draw_event(body: list[str], x: float, y: float, e: JianpuEvent,
                measure: list[JianpuEvent], i: int) -> None:
    glyph = _digit(e)
    # accidental just before the digit
    tx = x
    if e.acc:
        body.append(_text(x - 12, y - 16, e.acc, size=SUB_SIZE, cls="acc"))
    body.append(_text(tx, y, glyph, size=DIGIT_SIZE, cls="digit"))

    # augmentation dot(s) to the right of the digit
    for d in range(e.dots):
        body.append(_dot(tx + DIGIT_SIZE * 0.62 + d * 9, y - 6, r=2.6, cls="dot"))

    # length dashes to the right
    dx = tx + DIGIT_SIZE * 0.72 + 10 * e.dots
    for _ in range(e.dashes):
        body.append(_line(dx, y - 6, dx + 22, y - 6, cls="dash"))
        dx += 28

    # octave dots (above for +oct, below for -oct)
    for k in range(abs(e.oct)):
        cy = (y - 34 - k * 11) if e.oct > 0 else (y + 18 + k * 11)
        body.append(_dot(tx + DIGIT_SIZE * 0.32, cy, r=2.4, cls="dot"))

    # underlines: continuous when the event shares a beam group with the next
    if e.underlines > 0:
        shared = (i + 1 < len(measure) and measure[i + 1].beam_group == e.beam_group
                  and e.beam_group >= 0)
        span = (_advance(e) + 4) if shared else (_advance(e) * 0.7)
        for u in range(e.underlines):
            uy = y + 12 + u * 7
            body.append(_line(tx, uy, tx + span, uy, cls="beam"))


# --- primitive builders ---------------------------------------------------

def _text(x: float, y: float, s: str, size: int = 34, cls: str = "") -> str:
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" '
            f'class="{cls}">{escape(s)}</text>')


def _line(x1: float, y1: float, x2: float, y2: float, cls: str = "") -> str:
    return (f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
            f'class="{cls}"/>')


def _dot(cx: float, cy: float, r: float = 2.4, cls: str = "dot") -> str:
    return f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r}" class="{cls}"/>'


_CSS = """
  text { font-family: 'DejaVu Sans', 'Segoe UI', Arial, sans-serif; fill:#111; }
  .digit { font-weight:600; }
  .acc { fill:#111; }
  .mnum { fill:#888; font-size:16px; }
  .dot { fill:#111; }
  .beam, .dash, .bar { stroke:#111; stroke-width:2; stroke-linecap:round; }
  .dash { stroke-width:2.4; }
  .bar { stroke-width:1.6; }
  .title { font-size:26px; font-weight:700; }
  .meta { font-size:16px; fill:#333; }
"""


def _wrap_svg(width: float, height: float, body: list[str],
              score: JianpuScore) -> str:
    head = []
    ty = 34
    if score.title:
        head.append(_text(PAD_X, ty, score.title, size=26, cls="title"))
        ty += 26
    meta = "  ".join(x for x in [
        score.key_label or "", score.meter or "",
        f"♩={score.tempo}" if score.tempo else "",
    ] if x)
    if meta:
        head.append(_text(PAD_X, ty + 4, meta, size=16, cls="meta"))
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width:.0f}" '
        f'height="{height:.0f}" viewBox="0 0 {width:.0f} {height:.0f}">'
        f'<style>{_CSS}</style>'
        f'<rect width="100%" height="100%" fill="#fff"/>'
        + "".join(head) + "".join(body) + "</svg>"
    )


# --- optional PNG rendering (Pillow) --------------------------------------
# Same layout as the SVG, rasterised server-side so the API can return a PNG
# without a browser canvas. Pillow is imported lazily; SVG remains the default.

def to_png(score: JianpuScore, *, measures_per_line: int = 4,
           scale: float = 2.0) -> bytes:
    """Render a :class:`JianpuScore` to PNG bytes via Pillow."""
    from io import BytesIO

    from PIL import Image, ImageDraw, ImageFont

    measures = score.measures()
    widths = [max(COL, sum(_advance(e) for e in m)) for m in measures] or [COL]
    ncols = measures_per_line if measures else 1
    rows = (len(measures) + ncols - 1) // ncols if measures else 1
    W = int((PAD_X * 2 + sum(widths[:ncols])) * scale)
    H = int((PAD_Y + ROW_H * rows + 30) * scale)

    img = Image.new("RGB", (W, H), "#ffffff")
    d = ImageDraw.Draw(img)
    font = _load_font(int(DIGIT_SIZE * scale))
    sub = _load_font(int(SUB_SIZE * scale))
    small = _load_font(int(16 * scale))

    if score.title:
        d.text((PAD_X * scale, 20 * scale), score.title, fill="#111", font=font)
    y0 = PAD_Y * scale
    for r in range(rows):
        y = y0 + r * ROW_H * scale
        x = PAD_X * scale
        a, b = r * ncols, min((r + 1) * ncols, len(measures))
        if a < len(measures):
            d.text((x - 34 * scale, y - 34 * scale),
                   f"({measures[a][0].measure or a + 1})", fill="#888", font=small)
        for mi in range(a, b):
            m = measures[mi]
            cx = x
            for i, e in enumerate(m):
                _draw_event_png(d, cx, y, e, m, i, font, sub, scale)
                cx += _advance(e) * scale
            d.line([(x + widths[mi] * scale - 6 * scale, y - 40 * scale),
                    (x + widths[mi] * scale - 6 * scale, y + 22 * scale)],
                   fill="#111", width=max(1, int(1.6 * scale)))
            x += widths[mi] * scale

    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _load_font(size: int):
    from PIL import ImageFont
    for name in ("DejaVuSans.ttf", "arial.ttf", "segoeui.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            continue
    try:
        return ImageFont.load_default(size)
    except TypeError:
        return ImageFont.load_default()


def _draw_event_png(d, x, y, e, measure, i, font, sub, scale) -> None:
    glyph = _digit(e)
    if e.acc:
        d.text((x - 12 * scale, y - 16 * scale), e.acc, fill="#111", font=sub)
    d.text((x, y), glyph, fill="#111", font=font)
    for k in range(e.dots):
        cx = x + DIGIT_SIZE * 0.62 * scale + k * 9 * scale
        cy = y - 6 * scale
        d.ellipse([cx - 2.6 * scale, cy - 2.6 * scale, cx + 2.6 * scale, cy + 2.6 * scale], fill="#111")
    dx = x + DIGIT_SIZE * 0.72 * scale + 10 * scale * e.dots
    for _ in range(e.dashes):
        d.line([(dx, y - 6 * scale), (dx + 22 * scale, y - 6 * scale)], fill="#111", width=max(1, int(2.4 * scale)))
        dx += 28 * scale
    for k in range(abs(e.oct)):
        cy = (y - 34 * scale - k * 11 * scale) if e.oct > 0 else (y + 18 * scale + k * 11 * scale)
        cx = x + DIGIT_SIZE * 0.32 * scale
        d.ellipse([cx - 2.4 * scale, cy - 2.4 * scale, cx + 2.4 * scale, cy + 2.4 * scale], fill="#111")
    if e.underlines > 0:
        shared = (i + 1 < len(measure) and measure[i + 1].beam_group == e.beam_group and e.beam_group >= 0)
        span = (_advance(e) + 4) if shared else (_advance(e) * 0.7)
        for u in range(e.underlines):
            uy = y + 12 * scale + u * 7 * scale
            d.line([(x, uy), (x + span * scale, uy)], fill="#111", width=max(1, int(2 * scale)))
