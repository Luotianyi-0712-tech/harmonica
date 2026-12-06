"""Preprocessing + notation-family classification (M7a).

Fast tests only: no OMR model is loaded here, so the whole file runs in a couple
of seconds and can gate every commit.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine.omr import preprocess                       # noqa: E402
from engine.omr.classify import (classify,              # noqa: E402
                                 classify_bytes)

FIXTURES = ROOT / "tests" / "fixtures" / "omr"
SAMPLES = ROOT / "tests" / "fixtures" / "repo-samples"

needs_samples = pytest.mark.skipif(
    not (SAMPLES / "twinkle.jianpu.png").exists(),
    reason="repository samples (tests/fixtures/repo-samples) are not present",
)


def _fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


# ---------------------------------------------------------------------------
# preprocessing
# ---------------------------------------------------------------------------


def test_prepare_png_keeps_size_band():
    prepared = preprocess.prepare(_fixture("tab_6line.png"), "tab.png")
    # upscaled before trimming, so the final longest side can dip below the
    # target by the amount of margin that was removed
    assert 1400 <= max(prepared.size) <= 3500
    assert prepared.source == "image"
    assert prepared.page == 1 and prepared.pages == 1
    assert prepared.png[:8] == b"\x89PNG\r\n\x1a\n"


def test_prepare_upcasts_tiny_image():
    small = preprocess.prepare(_fixture("blank.png"), "blank.png")
    assert max(small.size) >= preprocess.MIN_SIDE


def test_prepare_rejects_garbage():
    with pytest.raises(ValueError):
        preprocess.prepare(b"not an image at all", "note.txt")


def test_prepare_rejects_empty():
    with pytest.raises(ValueError):
        preprocess.prepare(b"", "empty.png")


def test_exif_orientation_is_applied():
    """Orientation=6 means "rotate 90° CW to display"; the pixels are stored
    sideways. Without exif_transpose the staff lines would come out vertical."""
    prepared = preprocess.prepare(_fixture("exif_rotated.jpg"), "photo.jpg")
    assert prepared.width > prepared.height, prepared.size
    info = classify(prepared.to_array())
    assert info.notation == "staff"


def test_deskew_rotated_page():
    """A 4° tilt must be detected and corrected, and leave the page axis-aligned."""
    import cv2

    from engine.omr.preprocess import decode_image

    gray, _ = decode_image(_fixture("tab_6line.png"))
    h, w = gray.shape
    matrix = cv2.getRotationMatrix2D((w / 2, h / 2), 4.0, 1.0)
    rotated = cv2.warpAffine(gray, matrix, (w, h), borderValue=255)
    ok, buf = cv2.imencode(".png", rotated)
    assert ok
    prepared = preprocess.prepare(buf.tobytes(), "rotated.png", do_trim=False)
    assert 1.0 <= abs(prepared.rotation) <= 8.0, prepared.rotation
    info = classify(prepared.to_array())
    assert info.notation == "tab"


def test_straight_image_is_not_rotated():
    prepared = preprocess.prepare(_fixture("tab_6line.png"), "tab.png")
    assert abs(prepared.rotation) < 0.5


def test_trim_removes_white_margin():
    from PIL import Image

    wide = Image.new("L", (1200, 900), 255)
    for y in range(300, 500, 20):
        wide.paste(0, (200, y, 1000, y + 3))
    import io

    buf = io.BytesIO()
    wide.save(buf, format="PNG")
    prepared = preprocess.prepare(buf.getvalue(), "wide.png", do_trim=True)
    assert prepared.height < 0.7 * 900 * (prepared.width / 1200)


def test_pdf_renders_requested_page():
    pdf = SAMPLES / "cwmrhondda.pdf"
    if not pdf.exists():
        pytest.skip("PDF sample missing")
    data = pdf.read_bytes()
    assert preprocess.is_pdf(data, pdf.name)
    assert preprocess.pdf_page_count(data) == 2
    first = preprocess.prepare(data, pdf.name, page=1)
    second = preprocess.prepare(data, pdf.name, page=2)
    assert first.page == 1 and second.page == 2
    assert first.pages == 2
    assert first.width > 1000 and second.width > 1000
    # beyond the last page clamps instead of failing
    clamped = preprocess.prepare(data, pdf.name, page=99)
    assert clamped.page == 2


def test_pdf_page_two_is_a_score():
    """Page 1 of the sample is a cover; page 2 carries the music."""
    pdf = SAMPLES / "cwmrhondda.pdf"
    if not pdf.exists():
        pytest.skip("PDF sample missing")
    prepared = preprocess.prepare(pdf.read_bytes(), pdf.name, page=2)
    info = classify(prepared.to_array())
    assert info.notation == "staff"
    assert info.confidence >= 0.85


def test_ascii_temp_path_for_cjk_cwd(tmp_path, monkeypatch):
    """cv2/pdftoppm cannot open CJK paths on some builds; temp files are ASCII."""
    chinese = tmp_path / "中文目录"
    chinese.mkdir()
    monkeypatch.chdir(chinese)
    prepared = preprocess.prepare(_fixture("jianpu_beams.png"), "简谱.png")
    assert prepared.width > 0
    with preprocess.ascii_tempdir("omr_test_") as td:
        assert all(ord(ch) < 128 for ch in str(td)), td
        copied = preprocess.copy_to_temp(prepared.png, ".png", td)
        assert copied.name == "input.png"
        assert preprocess.decode_image(copied.read_bytes())[0].size > 0


# ---------------------------------------------------------------------------
# classification
# ---------------------------------------------------------------------------


def test_classify_staff_sample():
    image = SAMPLES / "cwmrhondda_p2.png"
    if not image.exists():
        pytest.skip("staff sample missing")
    info, prepared = classify_bytes(image.read_bytes(), image.name)
    assert info.notation == "staff"
    assert info.confidence >= 0.9
    assert info.groups.count(5) >= 2, info.groups


def test_classify_jianpu_samples():
    for name in ("twinkle.jianpu.png", "cwmrhondda.jianpu.png"):
        image = SAMPLES / name
        if not image.exists():
            pytest.skip("jianpu sample missing")
        info, _ = classify_bytes(image.read_bytes(), name)
        assert info.notation == "jianpu", (name, info.reason)
        assert info.glyphs >= 10


def test_classify_tab_fixture():
    info, _ = classify_bytes(_fixture("tab_6line.png"), "tab.png")
    assert info.notation == "tab"
    assert 4 in info.regular_groups or 6 in info.regular_groups


def test_classify_blank_page_is_unknown():
    info, _ = classify_bytes(_fixture("blank.png"), "blank.png")
    assert info.notation == "unknown"
    assert info.confidence == 0.0


def test_classify_beams_fixture_is_jianpu():
    info, _ = classify_bytes(_fixture("jianpu_beams.png"), "j.png")
    assert info.notation == "jianpu"


def test_classify_text_heavy_page_is_unknown():
    """A book cover has hundreds of glyphs; it must not be sold as a score.

    Regression: the decorative border rules looked like barlines and the body
    text looked like digits, so the cover used to come back as ``jianpu`` and
    the OCR then produced garbage.
    """
    cover = SAMPLES / "cwmrhondda.png"
    if not cover.exists():
        pytest.skip("cover sample missing")
    info, _ = classify_bytes(cover.read_bytes(), cover.name)
    assert info.notation == "unknown", info.reason
    assert info.confidence < 0.6
    assert "文字" in info.reason or "封面" in info.reason
