"""P0 jianpu-OCR tests: lyrics filtering, token tolerance, measure repair.

Fast tests cover the pure helpers (no RapidOCR); the ``slow`` tests run the real
runner on the clean reference fixtures and on the 简谱之家 童话 page that used
to fail with ``ERR_FORMAT``.

Acceptance targets (docs/v3/p0-plan.md §2.3, Lead-revised):
J1 16-page parse_ok, J2 median measures_ok/checked, J3 ERR_FORMAT=0, J4 童话
445698 parses with ≥8 measures / ≥60 notes, J5 clean fixtures do not regress,
J6 page time, J7 editable text + low confidence retained.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine.jianputext import parse_number_text          # noqa: E402

# 简谱 OCR 走 RapidOCR；未装时整模块跳过。
pytest.importorskip("rapidocr", reason="简谱 OCR 依赖 rapidocr")
from engine.omr import preprocess                        # noqa: E402
from tools import jianpu_omr_rapid as rapid              # noqa: E402
from tools.bench_jianpu_ocr import (measure_quality,     # noqa: E402
                                    parse_quality, summarise)

TWINKLE = ROOT / "tests" / "fixtures" / "repo-samples" / "twinkle.jianpu.png"
F01 = ROOT / "tests" / "fixtures" / "jianpu" / "reference" / "f01_all_durations.png"
F03 = ROOT / "tests" / "fixtures" / "jianpu" / "reference" / "f03_triplet.png"
TONGHUA = (Path("/home/luo/dsh/tmp/jianpu-bench/src")
           / "童话_445698_1.gif")


def word(text: str, x0: int, y0: int, x1: int, y1: int,
         score: float = 0.99) -> rapid.Word:
    return rapid.Word(text, score, x0, y0, x1, y1)


# ---------------------------------------------------------------------------
# token / line filtering (fast, no OCR)
# ---------------------------------------------------------------------------


def test_sanitize_word_text_only_keeps_number_notation():
    assert rapid.sanitize_word_text("１２８9|") == ("12|", 2)
    assert rapid.sanitize_word_text("18") == ("1", 1)
    assert rapid.sanitize_word_text("|") == ("|", 0)
    assert rapid.sanitize_word_text("歌词") == ("", 0)


def test_is_note_word_rejects_8_and_9():
    assert rapid._is_note_word("123") is True
    assert rapid._is_note_word("0") is True
    assert rapid._is_note_word("8") is False
    assert rapid._is_note_word("9") is False
    assert rapid._is_note_word("(1)") is False  # printed measure number


def test_filter_drops_lyrics_measure_labels_and_noise_rows():
    low: list[dict] = []
    warnings: list[str] = []
    words = [
        # notation row 1 (y≈100, height 30)
        word("1", 10, 100, 30, 130), word("2", 40, 100, 60, 130),
        word("3", 70, 100, 90, 130),
        # lyric row below, smaller glyphs (y≈150, height 15)
        word("1", 10, 150, 30, 165), word("2", 40, 150, 60, 165),
        # lyric words, measure label and a non-note digit 8
        word("歌词", 10, 200, 80, 230), word("8", 10, 240, 30, 270),
        word("(1)", 10, 280, 40, 310),
        # page-edge speckle
        word("3", 2, 2, 12, 12),
    ]
    rows, stats = rapid.filter_notation_words(
        words, low_confidence=low, warnings=warnings, image_shape=(400, 300))

    assert [[w.text for w in row] for row in rows] == [["1", "2", "3"]]
    assert stats["lyrics_rows"] == 1
    assert stats["noise_words"] >= 2          # 歌词 + 8 + (1)
    assert stats["dropped_digits"] == 1       # the 8
    assert warnings and "歌词" in warnings[0]
    assert low and low[0]["stage"] == "line_filter"


def test_filter_reports_even_when_every_word_is_dropped():
    low: list[dict] = []
    warnings: list[str] = []
    rows, stats = rapid.filter_notation_words(
        [word("歌词", 0, 0, 20, 20), word("8", 30, 0, 40, 20)],
        low_confidence=low, warnings=warnings, image_shape=(100, 100))
    assert rows == []
    assert stats["noise_words"] >= 2
    assert warnings and low


# ---------------------------------------------------------------------------
# final text repair: the parser is strict, the runner output is not allowed to
# fail the page (J3)
# ---------------------------------------------------------------------------


def test_sanitize_text_repairs_illegal_tokens_and_keeps_layout():
    text = "1=C 4/4\n1 2 8 | 3 (4 5 | 6 7 0"
    low: list[dict] = []
    warnings: list[str] = []
    cleaned, dropped = rapid.sanitize_text(
        text, warnings=warnings, low_confidence=low)

    assert dropped, "8 and the unmatched '(' token must be dropped"
    assert cleaned.splitlines()[0] == "1=C 4/4"
    assert len(cleaned.splitlines()) == 2, "header/newline layout must be kept"
    score = parse_number_text(cleaned)          # must not raise
    assert score.voices[0].notes
    assert warnings and "过滤" in warnings[0]
    assert low and low[0]["reasons"] == ["illegal_token"]


def test_sanitize_text_drops_bad_header_without_losing_body():
    cleaned, dropped = rapid.sanitize_text(
        "1=H 4/4\n1 2 3 4 | 5", warnings=[], low_confidence=[])
    assert dropped and "1=H" in dropped
    assert cleaned.startswith("4/4\n") or cleaned.startswith("1 2 3 4")
    assert parse_number_text(cleaned).voices[0].notes


def test_sanitize_text_is_idempotent_on_valid_text():
    text = "1=C 4/4\n1 1 5 5 | 6 6 5～ | 4 4 3 3 | 2 2 1～ |"
    cleaned, dropped = rapid.sanitize_text(
        text, warnings=[], low_confidence=[])
    assert cleaned == text
    assert dropped == []


# ---------------------------------------------------------------------------
# measure repair (J2)
# ---------------------------------------------------------------------------


def _cells(count: int) -> list[rapid.Cell]:
    return [rapid.Cell("1", i * 10, i * 10 + 8, 0, 10) for i in range(count)]


def test_greedy_split_cuts_at_the_meter():
    rows = [_cells(6)]
    cuts = rapid._greedy_splits(rows, [(0, i) for i in range(6)], 4.0)
    assert cuts == [(0, 3)]


def test_overfull_measure_is_split_and_tail_padded():
    rows = [_cells(6)]
    low: list[dict] = []
    warnings: list[str] = []
    rapid.apply_music_constraints(rows, meter="4/4",
                                  low_confidence=low, warnings=warnings)
    tokens = [cell.token() for cell in rows[0]]
    assert tokens.count("|") == 1
    text = rapid.render_text(rows, key="C", meter="4/4")
    score = parse_number_text(text)
    assert len(score.voices[0].notes) == 6
    ok, checked = measure_quality(text)
    assert (ok, checked) == (2, 2)       # rest padding closes the tail bar
    assert any("自动补小节线" in w for w in warnings)
    assert any("补休止符" in w for w in warnings)


def test_short_measure_counts_rests_in_the_benchmark():
    text = "1=C 4/4\n1 2 | 0 0 0 0 | 1 2 3 4"
    ok, checked = measure_quality(text)
    assert checked == 3
    assert ok == 2                        # first bar is short, second/last full


# ---------------------------------------------------------------------------
# benchmark helpers (used by tools/bench_jianpu_ocr.py)
# ---------------------------------------------------------------------------


def test_parse_quality_reports_parse_error():
    bad = parse_quality("1=C 4/4\n1 2 %%%")
    assert bad["parse_ok"] is False
    assert bad["err"]
    assert bad["notes"] == 0


def test_summarise_sets_j_checks():
    rows = [{"file": f"x{i}.png", "parse_ok": True, "notes": 40,
             "measures_ok": 6, "measures_checked": 8, "elapsed": 10.0,
             "err": ""} for i in range(13)]
    rows.append({"file": "童话_445698_1.gif", "parse_ok": True, "notes": 80,
                 "measures_ok": 10, "measures_checked": 10, "elapsed": 20.0,
                 "err": ""})
    summary = summarise(rows)
    assert summary["j1"] is True
    assert summary["j1_floor"] is True
    assert summary["j2"] is True
    assert summary["j3"] is True
    assert summary["j4"] is True
    assert summary["j6"] is True


def test_summarise_excludes_staff_pages_from_j_metrics():
    jianpu = [{"file": f"j{i}.png", "notation": "jianpu", "parse_ok": True,
               "notes": 40, "measures_ok": 8, "measures_checked": 8,
               "elapsed": 10.0, "err": ""} for i in range(12)]
    jianpu.append({"file": "童话_445698_1.gif", "notation": "unknown",
                   "parse_ok": True, "notes": 80, "measures_ok": 10,
                   "measures_checked": 10, "elapsed": 20.0, "err": ""})
    staff = [{"file": f"s{i}.png", "notation": "staff", "parse_ok": False,
              "notes": 0, "measures_ok": 0, "measures_checked": 0,
              "elapsed": 100.0, "err": "wrong engine: staff"} for i in range(3)]
    summary = summarise(jianpu + staff)
    assert summary["pages"] == 16
    assert summary["scored_pages"] == 13
    assert summary["parse_ok"] == 13
    assert summary["j1"] is True
    assert summary["j3"] is True
    assert summary["j6"] is True
    assert len(summary["staff_pages"]) == 3
    assert summary["max_seconds"] == 20.0       # staff timing excluded


def test_parse_quality_marks_empty_output_as_empty_not_err_format():
    quality = parse_quality("")
    assert quality["empty"] is True
    assert quality["err"] == ""
    assert quality["parse_ok"] is False


# ---------------------------------------------------------------------------
# preprocessing (fast)
# ---------------------------------------------------------------------------


def test_resize_jianpu_uses_1600_2000_height_band():
    portrait = np.full((887, 630), 255, dtype=np.uint8)
    resized, scale = preprocess.resize_jianpu(portrait)
    assert resized.shape[0] == 1600
    assert scale > 1.0

    landscape = np.full((520, 1216), 255, dtype=np.uint8)
    resized, _ = preprocess.resize_jianpu(landscape)
    assert max(resized.shape) == 1600

    large = np.full((3000, 2000), 255, dtype=np.uint8)
    resized, _ = preprocess.resize_jianpu(large)
    assert max(resized.shape) == preprocess.JIANPU_MAX_SIDE


def test_prepare_jianpu_returns_prepared_image():
    import cv2

    canvas = np.full((900, 630), 255, dtype=np.uint8)
    cv2.putText(canvas, "1 2 3 4 5 6 7", (40, 500),
                cv2.FONT_HERSHEY_SIMPLEX, 1.2, 0, 3)
    ok, encoded = cv2.imencode(".png", canvas)
    assert ok
    prepared = preprocess.prepare_jianpu(encoded.tobytes(), "synthetic.png")
    assert prepared.width >= 32 and prepared.height >= 32
    assert prepared.scale > 0
    assert prepared.to_array().shape == (prepared.height, prepared.width)


# ---------------------------------------------------------------------------
# real OCR regression (slow): clean fixtures must not decline (J5), 童话 must
# parse (J4), editable text/low confidence retained (J7)
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def twinkle_old_path():
    if not TWINKLE.exists():
        pytest.skip("twinkle fixture missing")
    prepared = preprocess.prepare(TWINKLE.read_bytes(), TWINKLE.name)
    return rapid.recognize_gray(prepared.to_array())


@pytest.fixture(scope="module")
def twinkle_jianpu_path():
    if not TWINKLE.exists():
        pytest.skip("twinkle fixture missing")
    prepared = preprocess.prepare_jianpu(TWINKLE.read_bytes(), TWINKLE.name)
    return rapid.recognize_gray(prepared.to_array())


@pytest.mark.slow
def test_twinkle_stays_note_perfect(twinkle_old_path):
    result = twinkle_old_path
    text = result["text"]
    assert text.startswith("1=C")
    lines = [line for line in text.splitlines() if line.strip()]
    assert lines[1].split() == [
        "1", "1", "5", "5", "|", "6", "6", "5～", "|",
        "4", "4", "3", "3", "|", "2", "2", "1～", "|",
    ]
    score = parse_number_text(text)
    assert len(score.voices[0].notes) == 14
    ok, checked = measure_quality(text)
    assert (ok, checked) == (4, 4)


@pytest.mark.slow
def test_twinkle_is_stable_through_jianpu_preprocess(twinkle_jianpu_path):
    result = twinkle_jianpu_path
    score = parse_number_text(result["text"])
    assert len(score.voices[0].notes) == 14
    ok, checked = measure_quality(result["text"])
    assert (ok, checked) == (4, 4)


@pytest.mark.slow
@pytest.mark.parametrize("path", [F01, F03])
def test_clean_reference_fixtures_still_parse(path):
    if not path.exists():
        pytest.skip(f"{path.name} missing")
    prepared = preprocess.prepare_jianpu(path.read_bytes(), path.name)
    result = rapid.recognize_gray(prepared.to_array())
    quality = parse_quality(result["text"])
    assert quality["parse_ok"] is True
    assert quality["err"] == ""
    assert quality["notes"] >= 8, quality
    assert result["text"].startswith("1=")
    assert result["low_confidence"] is not None


@pytest.mark.slow
def test_tonghua_445698_parses_with_enough_measures_and_notes():
    if not TONGHUA.exists():
        pytest.skip("童话_445698 corpus image missing")
    prepared = preprocess.prepare_jianpu(TONGHUA.read_bytes(), TONGHUA.name)
    result = rapid.recognize_gray(prepared.to_array())
    quality = parse_quality(result["text"])
    # J3: no ERR_FORMAT on this page any more
    assert quality["err"] == ""
    assert quality["parse_ok"] is True
    # J4: ≥8 measures / ≥60 notes
    assert quality["measures_checked"] >= 8
    assert quality["notes"] >= 60
    # J7: editable text + low-confidence entries are retained
    assert len(result["text"]) > 100
    assert result["low_confidence"]
