"""Render jianpu layout to SVG / PNG / PDF.

SVG is the canonical vector output; PNG is 300 dpi via Pillow; PDF is a
multi-page image PDF via Pillow (zero extra deps). All three consume the same
``layout`` geometry so preview and export match.
"""
from __future__ import annotations

from io import BytesIO
from xml.sax.saxutils import escape

from .ir import JianpuScore
from .layout import PAGE_H, PAGE_W, layout_all

CSS = """
  text { font-family: 'Noto Sans CJK SC', 'Noto Sans SC', 'DejaVu Sans', sans-serif; }
  .digit { font-weight: 600; fill: #111; }
  .rest { font-weight: 500; fill: #666; }
  .acc { fill: #111; font-weight: 600; }
  .octave, .aug { fill: #111; }
  .beam, .dash { stroke: #111; stroke-linecap: round; fill: none; }
  .barline { stroke: #222; fill: none; }
  .tie { stroke: #222; stroke-width: 2.5; fill: none; }
  .tuplet { fill: #222; font-weight: 600; }
  .header { font-weight: 700; fill: #111; }
  .meta { fill: #333; }
  .footer { fill: #888; }
"""


def _score_pages(score: JianpuScore, measures_per_line: int) -> list[dict]:
    return layout_all(score, measures_per_line=measures_per_line)


def _svg_item(item: dict) -> str:
    t = item.get("type")
    if t == "text":
        cls = escape(str(item.get("class", "")))
        size = item.get("size", 34)
        anchor = ' text-anchor="middle"' if cls == "header" else ""
        return (f'<text x="{item["x"]}" y="{item["y"]}" font-size="{size}" '
                f'class="{cls}"{anchor}>{escape(str(item.get("text", "")))}</text>')
    if t == "dot":
        return (f'<circle cx="{item["cx"]}" cy="{item["cy"]}" '
                f'r="{item["r"]}" class="{escape(str(item.get("class", "")))}"/>')
    if t == "line":
        return (f'<line x1="{item["x1"]}" y1="{item["y1"]}" '
                f'x2="{item["x2"]}" y2="{item["y2"]}" '
                f'stroke-width="{item.get("width", 3)}" '
                f'class="{escape(str(item.get("class", "")))}"/>')
    if t == "arc":
        return (f'<path d="M {item["x1"]} {item["y1"]} Q {item["cx"]} {item["cy"]} '
                f'{item["x2"]} {item["y2"]}" class="tie"/>')
    if t == "barline":
        style = item.get("style", "single")
        x = item["x"]
        if style == "end":
            return (f'<line x1="{x}" y1="{item["y1"]}" x2="{x}" y2="{item["y2"]}" '
                    f'stroke-width="2" class="barline"/>'
                    f'<line x1="{x - 9}" y1="{item["y1"]}" x2="{x - 9}" '
                    f'y2="{item["y2"]}" stroke-width="7" class="barline"/>')
        return (f'<line x1="{x}" y1="{item["y1"]}" x2="{x}" y2="{item["y2"]}" '
                f'stroke-width="2" class="barline"/>')
    if t == "tuplet":
        return (f'<text x="{item["x"] + item["width"] / 2}" y="{item["y"]}" '
                f'font-size="30" text-anchor="middle" class="tuplet">'
                f'{escape(str(item.get("text", "3")))}</text>'
                f'<line x1="{item["x"]}" y1="{item["y"] + 10}" '
                f'x2="{item["x"] + item["width"]}" y2="{item["y"] + 10}" '
                f'stroke="#222" stroke-width="2"/>')
    return ""


def layout_to_svg(doc: dict) -> str:
    page = doc.get("page", {})
    w = page.get("width", PAGE_W)
    h = page.get("height", PAGE_H)
    body = "".join(_svg_item(i) for i in doc.get("items", []))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
            f'viewBox="0 0 {w} {h}"><style>{CSS}</style>'
            f'<rect width="100%" height="100%" fill="#fff"/>{body}</svg>')


def to_svg(score: JianpuScore | dict, *, page: int = 1,
           measures_per_line: int = 4) -> str:
    if isinstance(score, dict):
        return layout_to_svg(score)
    pages = _score_pages(score, measures_per_line)
    return layout_to_svg(pages[max(0, min(page - 1, len(pages) - 1))])


def _font(size: int):
    from PIL import ImageFont
    for path in (
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "NotoSansCJK-Regular.ttc",
        "DejaVuSans.ttf",
    ):
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            continue
    try:
        return ImageFont.load_default(size)
    except TypeError:
        return ImageFont.load_default()


def _font_dejavu(size: int):
    from PIL import ImageFont
    for path in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                 "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            continue
    return _font(size)


def layout_to_png(doc: dict) -> bytes:
    from PIL import Image, ImageDraw

    page = doc.get("page", {})
    w = int(page.get("width", PAGE_W))
    h = int(page.get("height", PAGE_H))
    img = Image.new("RGB", (w, h), "#ffffff")
    d = ImageDraw.Draw(img)
    fonts: dict[int, object] = {}
    for item in doc.get("items", []):
        t = item.get("type")
        if t == "text":
            size = int(item.get("size", 34))
            text = str(item.get("text", ""))
            if "♩" in text:
                font = _font_dejavu(size)
            else:
                font = fonts.get(size) or fonts.setdefault(size, _font(size))
            cls = item.get("class", "")
            fill = "#888888" if cls == "footer" else ("#666666" if cls == "rest" else "#111111")
            anchor = "ms" if cls == "header" else "ls"
            try:
                d.text((item["x"], item["y"]), text,
                       font=font, fill=fill, anchor=anchor)
            except TypeError:
                d.text((item["x"], item["y"]), text,
                       font=font, fill=fill)
        elif t == "dot":
            r = float(item.get("r", 5))
            cx, cy = float(item["cx"]), float(item["cy"])
            d.ellipse([cx - r, cy - r, cx + r, cy + r], fill="#111111")
        elif t == "line":
            d.line([(item["x1"], item["y1"]), (item["x2"], item["y2"])],
                   fill="#111111", width=max(1, int(item.get("width", 3))))
        elif t == "arc":
            d.line([(item["x1"], item["y1"]), (item["cx"], item["cy"]),
                    (item["x2"], item["y2"])], fill="#222222", width=2)
        elif t == "barline":
            width = 7 if item.get("style") == "end" else 2
            d.line([(item["x"], item["y1"]), (item["x"], item["y2"])],
                   fill="#222222", width=width)
            if item.get("style") == "end":
                d.line([(item["x"] - 9, item["y1"]), (item["x"] - 9, item["y2"])],
                       fill="#222222", width=2)
        elif t == "tuplet":
            size = 30
            font = fonts.get(size) or fonts.setdefault(size, _font(size))
            d.text((item["x"] + item.get("width", 40) / 2, item["y"]),
                   str(item.get("text", "3")), font=font, fill="#222222",
                   anchor="ms")
            d.line([(item["x"], item["y"] + 10),
                    (item["x"] + item.get("width", 40), item["y"] + 10)],
                   fill="#222222", width=2)
    buf = BytesIO()
    img.save(buf, format="PNG", dpi=(300, 300))
    return buf.getvalue()


def to_png(score: JianpuScore | dict, *, page: int = 1,
           measures_per_line: int = 4) -> bytes:
    if isinstance(score, dict):
        return layout_to_png(score)
    pages = _score_pages(score, measures_per_line)
    return layout_to_png(pages[max(0, min(page - 1, len(pages) - 1))])


def to_pdf(score: JianpuScore | dict, *, measures_per_line: int = 4) -> bytes:
    from PIL import Image

    docs = [score] if isinstance(score, dict) else _score_pages(score, measures_per_line)
    images = [Image.open(BytesIO(layout_to_png(d))).convert("RGB") for d in docs]
    buf = BytesIO()
    if not images:
        images = [Image.new("RGB", (PAGE_W, PAGE_H), "#ffffff")]
    images[0].save(buf, format="PDF", save_all=True, append_images=images[1:],
                   resolution=300.0)
    return buf.getvalue()
