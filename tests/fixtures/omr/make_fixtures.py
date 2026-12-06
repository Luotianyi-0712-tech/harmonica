#!/usr/bin/env python
"""Generate the small OMR fixtures used by ``tests/test_omr_*.py``.

Run once (artefacts are committed)::

    .venv/bin/python tests/fixtures/omr/make_fixtures.py

Everything here is synthetic and license-free. The *real* samples stay in
``tests/fixtures/repo-samples/`` and are referenced by path from the tests, because they are
multi-megabyte scans that do not belong in git.
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
DIGIT_SIZE = 52


def _font(size: int = DIGIT_SIZE):
    try:
        return ImageFont.truetype(FONT, size)
    except OSError:  # pragma: no cover - host without dejavu
        return ImageFont.load_default()


def _digit(draw, x: int, y: int, text: str, font) -> tuple[int, int, int, int]:
    draw.text((x, y), text, fill=0, font=font)
    box = draw.textbbox((x, y), text, font=font)
    return box


def jianpu_beams(path: Path) -> None:
    """Digits with 减时线 (underlines), 八度点, 附点 and a barline.

    Geometry mirrors the repository samples: digit height 48 px, octave dot
    10x10 centred 20 px above the digit, dot to the right at mid height,
    underline 4 px tall 8 px below the digit, barline 2.5x digit height.
    """
    width, height = 1000, 260
    img = Image.new("L", (width, height), 255)
    draw = ImageDraw.Draw(img)
    font = _font()
    top, bottom = 120, 168
    items = [("1", 1), ("2", 1), ("3", 0), ("4", 0)]   # (digit, underlines)
    x = 60
    step = 110
    for digit, beams in items:
        box = _digit(draw, x, top, digit, font)
        cx = (box[0] + box[2]) // 2
        for row in range(beams):
            y = bottom + 8 + row * 9
            draw.rectangle([box[0] - 4, y, box[2] + 4, y + 4], fill=0)
        if digit in ("2",):                     # 附点
            draw.ellipse([box[2] + 8, (top + bottom) // 2, box[2] + 18,
                          (top + bottom) // 2 + 10], fill=0)
        if digit in ("3", "4"):                 # 高八度点
            draw.ellipse([cx - 5, top - 26, cx + 5, top - 16], fill=0)
        x += step
    # a barline then two more notes
    draw.rectangle([x - 30, top - 40, x - 27, bottom + 40], fill=0)
    for digit in ("5", "6"):
        box = _digit(draw, x, top, digit, font)
        x += step
    # 增时线 after the last note (drawn above the digit row, like the samples)
    draw.rectangle([x - step + 70, top - 26, x - step + 120, top - 22], fill=0)
    img.save(path)


def tab_six_lines(path: Path) -> None:
    """Six evenly spaced lines with fret numbers — a guitar tab page."""
    width, height = 900, 320
    img = Image.new("L", (width, height), 255)
    draw = ImageDraw.Draw(img)
    font = _font(34)
    top, gap = 80, 26
    for i in range(6):
        y = top + i * gap
        draw.line([(60, y), (width - 60, y)], fill=0, width=2)
    frets = [(0, "0"), (1, "2"), (2, "3"), (0, "5"), (3, "7"), (1, "0")]
    x = 120
    for string, fret in frets:
        y = top + string * gap - 18
        draw.text((x, y), fret, fill=255, font=font)   # knock the line out
        draw.text((x + 1, y), fret, fill=0, font=font)
        x += 110
    img.save(path)


def blank(path: Path) -> None:
    Image.new("L", (600, 400), 255).save(path)


def exif_rotated(path: Path) -> None:
    """An upright 600x300 image saved with EXIF Orientation=6 (rotate 90 CW).

    A correct preprocessor applies ``exif_transpose`` and returns 600x300; a
    naive ``cv2.imdecode`` returns 300x600 and the staff lines become vertical.
    """
    upright = Image.new("L", (600, 300), 255)
    draw = ImageDraw.Draw(upright)
    for i in range(5):
        draw.line([(40, 80 + i * 16), (560, 80 + i * 16)], fill=0, width=2)
    # store the pixels rotated 90° CCW and tag Orientation=6 ("rotate 90° CW
    # to display"), which is what a phone camera does with a portrait shot.
    stored = upright.transpose(Image.ROTATE_90)
    exif = stored.getexif()
    exif[274] = 6
    stored.save(path, exif=exif.tobytes())


def main() -> int:
    targets = {
        "jianpu_beams.png": jianpu_beams,
        "tab_6line.png": tab_six_lines,
        "blank.png": blank,
        "exif_rotated.jpg": exif_rotated,
    }
    for name, fn in targets.items():
        out = HERE / name
        fn(out)
        print(f"wrote {out.relative_to(HERE.parent.parent.parent)} "
              f"({out.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
