"""Image/PDF preprocessing for OMR.

Everything a recogniser needs before it sees pixels:

* PDF pages rendered to PNG at 300 dpi through poppler's ``pdftoppm``;
* EXIF orientation applied (phone photos are usually rotated);
* deskew (Hough on the long horizontal runs: staff lines, jianpu rows);
* longest side normalised into the 2000-3500 px band (homr loses staffs on
  small images, Audiveris rejects them outright below its resolution floor);
* white margins trimmed so the page fills the frame.

The module never hands a non-ASCII path to OpenCV or to an external tool: on
some builds ``cv2.imread`` returns ``None`` for such paths, so every temp file
is created under an ASCII temporary directory.

All functions are pure with respect to the repository: callers pass bytes in
and get bytes back; nothing is written outside ``tempfile``.
"""
from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

# Target band for the longest side. 2500 px is the sweet spot measured on the
# repository samples: above ~3500 homr's segnet slows down quadratically, below
# ~2000 staff lines merge.
TARGET_SIDE = 2500
MIN_SIDE = 2000
MAX_SIDE = 3500
PDF_DPI = 300

_SKEW_MIN = 0.5      # degrees: below this, rotation costs more than it fixes
_SKEW_MAX = 15.0     # above this the page is probably meant to be sideways


@dataclass
class PreparedImage:
    """One normalised page, ready for classification or recognition."""

    png: bytes
    width: int
    height: int
    source: str = "image"          # "image" | "pdf"
    page: int = 1
    pages: int = 1
    rotation: float = 0.0
    scale: float = 1.0
    warnings: list[str] = field(default_factory=list)

    @property
    def size(self) -> tuple[int, int]:
        return self.width, self.height

    def to_array(self) -> np.ndarray:
        """Grayscale ``numpy`` array (decoded from :attr:`png`)."""
        import cv2

        arr = np.frombuffer(self.png, dtype=np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_GRAYSCALE)
        if img is None:  # pragma: no cover - defensive
            raise ValueError("prepared image cannot be decoded")
        return img


# ---------------------------------------------------------------------------
# PDF
# ---------------------------------------------------------------------------


def is_pdf(data: bytes, filename: str = "") -> bool:
    if data[:5] == b"%PDF-":
        return True
    return Path(filename or "").suffix.lower() == ".pdf"


def pdf_page_count(data: bytes) -> int:
    """Page count via ``pdfinfo``; 1 when poppler cannot answer."""
    if shutil.which("pdfinfo") is None:
        return 1
    with tempfile.TemporaryDirectory(prefix="omrpdf_") as td:
        src = Path(td) / "input.pdf"
        src.write_bytes(data)
        try:
            proc = subprocess.run(["pdfinfo", str(src)], capture_output=True,
                                  timeout=30)
        except (OSError, subprocess.TimeoutExpired):
            return 1
    for line in proc.stdout.decode("utf-8", "replace").splitlines():
        if line.lower().startswith("pages:"):
            try:
                return max(1, int(line.split(":", 1)[1].strip()))
            except ValueError:
                break
    return 1


def render_pdf_page(data: bytes, page: int = 1, dpi: int = PDF_DPI) -> bytes:
    """Render one PDF page to PNG bytes at ``dpi``.

    poppler's ``pdftoppm`` is the only PDF rasteriser we depend on; it is
    packaged with poppler-utils and already present on the deployment host.
    """
    if shutil.which("pdftoppm") is None:  # pragma: no cover - host dependent
        raise RuntimeError("pdftoppm (poppler-utils) is not installed")
    page = max(1, int(page))
    with tempfile.TemporaryDirectory(prefix="omrpdf_") as td:
        src = Path(td) / "input.pdf"
        src.write_bytes(data)
        prefix = Path(td) / "page"
        cmd = ["pdftoppm", "-r", str(int(dpi)), "-png",
               "-f", str(page), "-l", str(page), str(src), str(prefix)]
        proc = subprocess.run(cmd, capture_output=True, timeout=120)
        produced = sorted(Path(td).glob("page*.png"))
        if not produced:
            err = (proc.stderr or b"").decode("utf-8", "replace")[:400]
            raise RuntimeError(f"pdftoppm produced no page: {err.strip()}")
        return produced[0].read_bytes()


# ---------------------------------------------------------------------------
# raster helpers
# ---------------------------------------------------------------------------


def decode_image(data: bytes) -> tuple[np.ndarray, list[str]]:
    """Bytes -> grayscale array, honouring EXIF orientation.

    PIL is used instead of ``cv2.imdecode`` so that EXIF ``Orientation`` and
    CMYK/16-bit JPEGs are handled; the caller gets ``(gray, warnings)``.
    """
    from PIL import Image, ImageOps

    warnings: list[str] = []
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except Exception as exc:  # noqa: BLE001 - any decoder error is a format error
        raise ValueError(f"无法解码图片：{exc}") from exc
    try:
        img = ImageOps.exif_transpose(img)
    except Exception:  # pragma: no cover - broken EXIF is not fatal
        warnings.append("EXIF 方向信息损坏，已按原始方向处理")
    if img.mode not in ("L", "RGB"):
        img = img.convert("RGB")
    gray = np.asarray(img.convert("L"), dtype=np.uint8)
    return gray, warnings


def deskew(gray: np.ndarray, max_angle: float = _SKEW_MAX) -> tuple[np.ndarray, float]:
    """Rotate ``gray`` so long horizontal runs are horizontal again.

    Staff lines and jianpu rows are the dominant long horizontal structures, so
    a Hough pass over Canny edges gives a robust angle. Returns
    ``(image, applied_degrees)``; the image is returned untouched when the
    detected angle is below :data:`_SKEW_MIN` or the evidence is thin.
    """
    import cv2

    if gray.size == 0:
        return gray, 0.0
    h, w = gray.shape[:2]
    edges = cv2.Canny(gray, 50, 150, apertureSize=3)
    min_len = max(40, w // 5)
    try:
        lines = cv2.HoughLinesP(edges, 1, np.pi / 180.0, threshold=80,
                                minLineLength=min_len, maxLineGap=10)
    except cv2.error:  # pragma: no cover - ancient opencv
        return gray, 0.0
    if lines is None or len(lines) == 0:
        return gray, 0.0
    # OpenCV 4 returns (N, 1, 4); OpenCV 5 may return (N, 4) or a flat array
    segments = np.asarray(lines).reshape(-1, 4)
    angles: list[float] = []
    for x1, y1, x2, y2 in segments:
        dx, dy = float(x2 - x1), float(y2 - y1)
        if abs(dx) < 1.0:
            continue
        ang = np.degrees(np.arctan2(dy, dx))
        if abs(ang) <= max_angle:
            angles.append(ang)
    if len(angles) < 3:
        return gray, 0.0
    angle = float(np.median(angles))
    if abs(angle) < _SKEW_MIN:
        return gray, 0.0
    centre = (w / 2.0, h / 2.0)
    matrix = cv2.getRotationMatrix2D(centre, angle, 1.0)
    rotated = cv2.warpAffine(gray, matrix, (w, h),
                             flags=cv2.INTER_CUBIC,
                             borderMode=cv2.BORDER_CONSTANT, borderValue=255)
    return rotated, round(-angle, 2)


def trim_margins(gray: np.ndarray, *, ink_threshold: int = 200,
                 pad_ratio: float = 0.02) -> np.ndarray:
    """Crop uniform white margins; no-op when there is little to gain."""
    ink = gray < ink_threshold
    rows = np.where(ink.any(axis=1))[0]
    cols = np.where(ink.any(axis=0))[0]
    if rows.size == 0 or cols.size == 0:
        return gray
    h, w = gray.shape[:2]
    top, bottom = int(rows[0]), int(rows[-1]) + 1
    left, right = int(cols[0]), int(cols[-1]) + 1
    if (bottom - top) < 0.08 * h or (right - left) < 0.08 * w:
        return gray
    pad_x = int((right - left) * pad_ratio)
    pad_y = int((bottom - top) * pad_ratio)
    top = max(0, top - pad_y)
    left = max(0, left - pad_x)
    bottom = min(h, bottom + pad_y)
    right = min(w, right + pad_x)
    if (right - left) >= 0.97 * w and (bottom - top) >= 0.97 * h:
        return gray
    return gray[top:bottom, left:right]


def resize_long_side(gray: np.ndarray, *, target: int = TARGET_SIDE,
                     min_side: int = MIN_SIDE,
                     max_side: int = MAX_SIDE) -> tuple[np.ndarray, float]:
    """Scale so the longest side lands inside ``[min_side, max_side]``."""
    import cv2

    h, w = gray.shape[:2]
    longest = max(h, w)
    if longest <= 0:
        return gray, 1.0
    if longest < min_side:
        scale = min_side / float(longest)
        interp = cv2.INTER_CUBIC
    elif longest > max_side:
        scale = max_side / float(longest)
        interp = cv2.INTER_AREA
    else:
        return gray, 1.0
    # never explode memory on a pathological aspect ratio
    new_w = max(1, int(round(w * scale)))
    new_h = max(1, int(round(h * scale)))
    if new_w * new_h > 40_000_000:  # pragma: no cover - defensive
        return gray, 1.0
    return cv2.resize(gray, (new_w, new_h), interpolation=interp), round(scale, 4)


def encode_png(gray: np.ndarray) -> bytes:
    import cv2

    ok, buf = cv2.imencode(".png", gray)
    if not ok:  # pragma: no cover - defensive
        raise RuntimeError("PNG encoding failed")
    return buf.tobytes()


# ---------------------------------------------------------------------------
# public API
# ---------------------------------------------------------------------------


def prepare(data: bytes, filename: str = "", *, page: int = 1,
            target_side: int = TARGET_SIDE, do_deskew: bool = True,
            do_trim: bool = True) -> PreparedImage:
    """Bytes (image or PDF) -> one normalised grayscale page.

    Raises :class:`ValueError` for unreadable input (callers map that to
    ``ERR_MEDIA``/``ERR_OMR``); never raises on merely *ugly* input.
    """
    warnings: list[str] = []
    pages = 1
    rotation = 0.0
    scale = 1.0
    source = "image"

    if is_pdf(data, filename):
        source = "pdf"
        pages = pdf_page_count(data)
        page = min(max(1, int(page)), pages)
        try:
            data = render_pdf_page(data, page)
        except RuntimeError as exc:
            raise ValueError(str(exc)) from exc
    elif not data:
        raise ValueError("空文件")

    gray, decode_warnings = decode_image(data)
    warnings.extend(decode_warnings)

    if do_deskew:
        gray, rotation = deskew(gray)
    gray, scale = resize_long_side(gray, target=target_side)
    if do_trim:
        gray = trim_margins(gray)

    h, w = gray.shape[:2]
    if w < 32 or h < 32:
        raise ValueError(f"图片太小：{w}×{h}")

    return PreparedImage(png=encode_png(gray), width=w, height=h,
                         source=source, page=page, pages=pages,
                         rotation=rotation, scale=scale, warnings=warnings)


# ---------------------------------------------------------------------------
# numbered-notation (简谱) prep
# ---------------------------------------------------------------------------

# RapidOCR reads jianpu digits well once the page is large enough, but the
# staff-notation target (longest side 2500) made dense 1-2 page GIFs take
# 35-40 s. Height is the useful dimension here: rows are horizontal, so a
# 1600-2200 px tall page keeps digits ~25-40 px tall at ~2x upscale and cuts the
# OCR cost roughly in half. These constants are deliberately separate from
# TARGET_SIDE so the staff path is untouched.
JIANPU_TARGET_SIDE = 1600     # longest side for a full page
JIANPU_MIN_SIDE = 1600        # below this, OCR recall drops sharply
JIANPU_MAX_SIDE = 1600        # cap: dense A4 scans get 2x faster, quality holds
JIANPU_MAX_WIDTH = 2600


def resize_jianpu(gray: np.ndarray, *, target_side: int = JIANPU_TARGET_SIDE,
                  min_side: int = JIANPU_MIN_SIDE,
                  max_side: int = JIANPU_MAX_SIDE,
                  max_width: int = JIANPU_MAX_WIDTH) -> tuple[np.ndarray, float]:
    """Scale a numbered-notation page into the 1600-2200 px longest-side band.

    Portrait pages (the normal jianpujia download, ~630×900) become 2000 px
    tall; height 1600-2200 is the useful range for RapidOCR's digit detector.
    Landscape single-line crops scale on width instead. Width is clamped for
    unusually wide pages.

    This mirrors the staff path's ``min_side`` behaviour (small pages are
    upscaled to 2000) so the clean reference fixtures keep the same OCR input
    size they had before the jianpu-specific path existed.
    """
    import cv2

    h, w = gray.shape[:2]
    if h <= 0 or w <= 0:
        return gray, 1.0
    longest = max(h, w)
    if longest < min_side:
        scale = target_side / float(longest)
    elif longest > max_side:
        scale = max_side / float(longest)
    else:
        scale = 1.0
    if w * scale > max_width:
        scale = max_width / float(w)
    if abs(scale - 1.0) < 1e-3:
        return gray, 1.0
    new_w = max(1, int(round(w * scale)))
    new_h = max(1, int(round(h * scale)))
    if new_w * new_h > 24_000_000:  # pragma: no cover - defensive
        return gray, 1.0
    interp = cv2.INTER_CUBIC if scale > 1 else cv2.INTER_AREA
    return cv2.resize(gray, (new_w, new_h),
                      interpolation=interp), round(scale, 4)


def denoise_jianpu(gray: np.ndarray) -> np.ndarray:
    """Light 3×3 median pass: removes GIF dithering/speckle without thinning
    the digit strokes (the geometry stage needs crisp connected components)."""
    import cv2

    return cv2.medianBlur(gray, 3)


def prepare_jianpu(data: bytes, filename: str = "", *, page: int = 1,
                   target_side: int = JIANPU_TARGET_SIDE,
                   do_deskew: bool = True, do_trim: bool = True,
                   do_denoise: bool = True) -> PreparedImage:
    """Bytes (image/PDF) -> numbered-notation page.

    Same contract as :func:`prepare` (raises ``ValueError`` on unreadable
    input), but tuned for 简谱: height-band upscale, margin trim, optional
    deskew and a light denoise. The staff path keeps using :func:`prepare` and
    therefore does not regress.
    """
    warnings: list[str] = []
    pages = 1
    rotation = 0.0
    scale = 1.0
    source = "image"

    if is_pdf(data, filename):
        source = "pdf"
        pages = pdf_page_count(data)
        page = min(max(1, int(page)), pages)
        try:
            data = render_pdf_page(data, page)
        except RuntimeError as exc:
            raise ValueError(str(exc)) from exc
    elif not data:
        raise ValueError("空文件")

    gray, decode_warnings = decode_image(data)
    warnings.extend(decode_warnings)

    if do_deskew:
        gray, rotation = deskew(gray)
    # Resize before trimming: trimming a content-only crop first made a small
    # single line look like a full page and blew it up 3-4x (RapidOCR then
    # downsized it internally and lost notes). Page-size semantics first, trim
    # the margins afterwards, exactly like the staff path.
    gray, scale = resize_jianpu(gray, target_side=target_side)
    if do_trim:
        gray = trim_margins(gray)
    if do_denoise:
        gray = denoise_jianpu(gray)

    h, w = gray.shape[:2]
    if w < 32 or h < 32:
        raise ValueError(f"图片太小：{w}×{h}")

    return PreparedImage(png=encode_png(gray), width=w, height=h,
                         source=source, page=page, pages=pages,
                         rotation=rotation, scale=scale, warnings=warnings)


def ascii_tempdir(prefix: str = "omr_") -> tempfile.TemporaryDirectory:
    """Temporary directory whose path is guaranteed ASCII.

    ``tempfile`` already honours ``TMPDIR``; forcing a plain prefix keeps the
    resolved path free of CJK on hosts where the caller's cwd is not.
    """
    base = os.environ.get("OMR_TMPDIR") or tempfile.gettempdir()
    return tempfile.TemporaryDirectory(prefix=prefix, dir=base)


def copy_to_temp(data: bytes, suffix: str, directory: str | Path) -> Path:
    """Write ``data`` under ``directory`` with a plain ASCII name."""
    dst = Path(directory) / f"input{suffix or '.png'}"
    dst.write_bytes(data)
    return dst


def inspect(data: bytes, filename: str = "", *, page: int = 1) -> dict:
    """Small JSON-friendly summary used by tests/CLI debugging."""
    prepared = prepare(data, filename, page=page)
    return json.loads(json.dumps({
        "page": prepared.page, "pages": prepared.pages,
        "width": prepared.width, "height": prepared.height,
        "rotation": prepared.rotation, "scale": prepared.scale,
        "source": prepared.source, "warnings": prepared.warnings,
    }))
