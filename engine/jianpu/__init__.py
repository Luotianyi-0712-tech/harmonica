"""Jianpu (数字简谱) IR + layout + rendering (v2).

Public entry points used by the pipeline:
``from_melody`` / ``from_score`` -> ``layout`` (contracts.md §5) ->
``to_svg`` / ``to_png`` / ``to_pdf`` (and the ``render_*`` aliases).
"""
from __future__ import annotations

from .ir import (JianpuEvent, JianpuScore, PitchContext, degree_of,
                 from_melody, from_notes, from_score, notate)
from .layout import (DPI, PAGE_H, PAGE_W, format_key_label, layout,
                     layout_all, to_dict)
from .render import (layout_to_png, layout_to_svg, render_pdf, render_png,
                     render_svg, to_pdf, to_png, to_svg)

__all__ = [
    "JianpuEvent", "JianpuScore", "PitchContext", "degree_of",
    "from_melody", "from_notes", "from_score", "notate",
    "layout", "layout_all", "to_dict", "format_key_label",
    "PAGE_W", "PAGE_H", "DPI",
    "layout_to_svg", "layout_to_png",
    "to_svg", "to_png", "to_pdf",
    "render_svg", "render_png", "render_pdf",
]
