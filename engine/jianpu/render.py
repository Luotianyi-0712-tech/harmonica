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
