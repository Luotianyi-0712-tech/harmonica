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
  .meta { fill: #333; font-family: 'DejaVu Sans', 'Noto Sans CJK SC', sans-serif; }
  .footer { fill: #888; }
"""


def _score_pages(score: JianpuScore, measures_per_line: int) -> list[dict]:
    return layout_all(score, measures_per_line=measures_per_line)


def _svg_item(item: dict) -> str:
    t = item.get("type")
    if t == "text":
        cls = escape(str(item.get("class", "")))
        size = item.get("size", 34)
        anchor = item.get("anchor", "start")
        attr = ""
        if anchor in ("middle", "end"):
            attr = f' text-anchor="{anchor}"'
        return (f'<text x="{item["x"]}" y="{item["y"]}" font-size="{size}" '
                f'class="{cls}"{attr}>{escape(str(item.get("text", "")))}</text>')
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
        x, y1, y2 = item["x"], item["y1"], item["y2"]

        def bar(dx: float, width: float) -> str:
            return (f'<line x1="{x + dx}" y1="{y1}" x2="{x + dx}" y2="{y2}" '
                    f'stroke-width="{width}" class="barline"/>')

        def dots(dx: float) -> str:
            cy1, cy2 = (y1 + y2) / 2 - 16, (y1 + y2) / 2 + 16
            return (f'<circle cx="{x + dx}" cy="{cy1}" r="5" fill="#222"/>'
                    f'<circle cx="{x + dx}" cy="{cy2}" r="5" fill="#222"/>')

        if style == "end":
            return bar(-9, 7) + bar(0, 2)
        if style == "double":
            return bar(-8, 2) + bar(0, 2)
        if style == "repeat_start":
            return bar(0, 7) + bar(9, 2) + dots(18)
        if style == "repeat_end":
            return bar(-9, 2) + bar(0, 7) + dots(-18)
        return bar(0, 2)
    if t == "tuplet":
        x, y, w = item["x"], item["y"], item["width"]
        base, top = y + 12, y + 4
        return (f'<text x="{x + w / 2}" y="{y}" font-size="30" '
                f'text-anchor="middle" class="tuplet">'
                f'{escape(str(item.get("text", "3")))}</text>'
                f'<line x1="{x}" y1="{base}" x2="{x + w}" y2="{base}" '
                f'stroke="#222" stroke-width="2"/>'
                f'<line x1="{x}" y1="{base}" x2="{x}" y2="{top}" '
                f'stroke="#222" stroke-width="2"/>'
                f'<line x1="{x + w}" y1="{base}" x2="{x + w}" y2="{top}" '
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
            # Noto CJK TTC: index 2 is the Simplified Chinese face (SC).
            if path.endswith(".ttc"):
                return ImageFont.truetype(path, size, index=2)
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
            # Noto CJK TTC: index 2 is the Simplified Chinese face (SC).
            if path.endswith(".ttc"):
                return ImageFont.truetype(path, size, index=2)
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
            font = fonts.get(size) or fonts.setdefault(size, _font(size))
            cls = item.get("class", "")
            fill = "#888888" if cls == "footer" else ("#666666" if cls == "rest" else "#111111")
            anchor = {"middle": "ms", "end": "rs"}.get(
                item.get("anchor", "start"), "ls")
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
            # smooth quadratic Bezier (no graphics library needed)
            x1, y1 = float(item["x1"]), float(item["y1"])
            cx, cy = float(item["cx"]), float(item["cy"])
            x2, y2 = float(item["x2"]), float(item["y2"])
            points = []
            for k in range(25):
                u = k / 24.0
                v = 1.0 - u
                points.append((v * v * x1 + 2 * v * u * cx + u * u * x2,
                               v * v * y1 + 2 * v * u * cy + u * u * y2))
            d.line(points, fill="#222222", width=2)
        elif t == "barline":
            style = item.get("style", "single")
            x, y1, y2 = item["x"], item["y1"], item["y2"]

            def bar(dx, width):
                d.line([(x + dx, y1), (x + dx, y2)], fill="#222222",
                       width=max(1, int(width)))

            def dots(dx):
                cy1, cy2 = (y1 + y2) / 2 - 16, (y1 + y2) / 2 + 16
                for cy in (cy1, cy2):
                    d.ellipse([x + dx - 5, cy - 5, x + dx + 5, cy + 5],
                              fill="#222222")

            if style == "end":
                bar(-9, 2); bar(0, 7)
            elif style == "double":
                bar(-8, 2); bar(0, 2)
            elif style == "repeat_start":
                bar(0, 7); bar(9, 2); dots(18)
            elif style == "repeat_end":
                bar(-9, 2); bar(0, 7); dots(-18)
            else:
                bar(0, 2)
        elif t == "tuplet":
            size = 30
            font = fonts.get(size) or fonts.setdefault(size, _font(size))
            x, y = item["x"], item["y"]
            w = item.get("width", 40)
            d.text((x + w / 2, y), str(item.get("text", "3")), font=font,
                   fill="#222222", anchor="ms")
            base, top = y + 12, y + 4
            d.line([(x, base), (x + w, base)], fill="#222222", width=2)
            d.line([(x, base), (x, top)], fill="#222222", width=2)
            d.line([(x + w, base), (x + w, top)], fill="#222222", width=2)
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


# canonical aliases (M4 calls render_svg/render_png/render_pdf)
render_svg = to_svg
render_png = to_png
render_pdf = to_pdf
