"""Jianpu recognition: RapidOCR + geometry + music-theory constraints (M7c).

The runner is a real subprocess in production, so the module-level fixture calls
the Python entry point once per image and shares the result across tests. Total
runtime on this box: ~6 s (twinkle), ~5 s (beams), ~17 s (dense page).
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine.jianputext import parse_number_text            # noqa: E402
from engine.omr import preprocess                          # noqa: E402
from engine.omr.jianpu import JianpuEngine                 # noqa: E402
from tools import jianpu_omr_rapid as runner               # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures" / "omr"
SAMPLES = ROOT / "tests" / "fixtures" / "repo-samples"

pytestmark = pytest.mark.skipif(
    not (SAMPLES / "twinkle.jianpu.png").exists(),
    reason="repository samples (tests/fixtures/repo-samples) are not present")


_FIXTURE_BYTES = (FIXTURES / "jianpu_beams.png").read_bytes()


def _recognize(path: Path) -> dict:
    data = path.read_bytes()
    prepared = preprocess.prepare(data, path.name)
    return runner.recognize_gray(prepared.to_array())


@pytest.fixture(scope="module")
def twinkle() -> dict:
    return _recognize(SAMPLES / "twinkle.jianpu.png")


@pytest.fixture(scope="module")
def beams() -> dict:
    return _recognize(FIXTURES / "jianpu_beams.png")


@pytest.fixture(scope="module")
def dense() -> dict:
    return _recognize(SAMPLES / "cwmrhondda.jianpu.png")


def _tokens(text: str) -> list[str]:
    lines = [line for line in text.splitlines() if line.strip()]
    assert lines and lines[0].startswith("1="), text
    return lines[1].split()


# ---------------------------------------------------------------------------
# happy path: the reference render must come out note-perfect
# ---------------------------------------------------------------------------


def test_twinkle_is_note_perfect(twinkle):
    assert twinkle["key"] == "C"
    assert twinkle["meter"] == "4/4"
    assert twinkle["notes"] == 14
    assert _tokens(twinkle["text"]) == [
        "1", "1", "5", "5", "|",
        "6", "6", "5～", "|",
        "4", "4", "3", "3", "|",
        "2", "2", "1～", "|",
    ]


def test_twinkle_roundtrips_through_the_text_parser(twinkle):
    score = parse_number_text(twinkle["text"])
    notes = score.voices[0].notes
    assert len(notes) == 14
    assert score.meter == "4/4"
    assert score.fifths == 0
    # the two 增时线 read as two-beat notes
    assert [n.duration for n in notes][6] == 2.0
    assert [n.duration for n in notes][-1] == 2.0


def test_twinkle_reports_defaulted_key_and_meter(twinkle):
    reasons = {r for item in twinkle["low_confidence"] for r in item["reasons"]}
    assert "key_defaulted" in reasons
    assert "meter_defaulted" in reasons
    assert any("调号" in w for w in twinkle["warnings"])


# ---------------------------------------------------------------------------
# geometry: underlines, octave dots, augmentation dot, dash, barline
# ---------------------------------------------------------------------------


def test_beams_octaves_and_dots_are_detected(beams):
    text = beams["text"]
    tokens = _tokens(text)
    assert "_" in text, f"减时线未识别：{text}"
    assert "【" in text, f"八度点未识别：{text}"
    assert "·" in text, f"附点未识别：{text}"
    assert "|" in text, f"小节线未识别：{text}"
    assert "～" in text, f"增时线未识别：{text}"
    assert tokens[0] == "1_"          # one underline
    assert "2_·" in tokens            # underline + augmentation dot
    assert beams["notes"] == 8


def test_beams_parse_to_a_playable_score(beams):
    score = parse_number_text(beams["text"])
    # 9 tokens on the page (bar included), two of them '0' rests
    assert len(_tokens(beams["text"])) == 9
    assert len(score.voices[0].notes) == 6
    # the underlined first note must be twice as fast as a plain one
    assert score.voices[0].notes[0].duration == pytest.approx(0.5)


# ---------------------------------------------------------------------------
# the dense real-world render
# ---------------------------------------------------------------------------


def test_dense_page_keeps_the_digit_stream(dense):
    tokens = [t for t in _tokens(dense["text"]) if t != "|"]
    # ~200 digits on the page; the exact number depends on OCR but the order of
    # magnitude and the absence of junk tokens are stable
    assert 180 <= dense["notes"] <= 230, dense["notes"]
    assert len(tokens) == dense["notes"]
    assert all(any(ch.isdigit() for ch in t) for t in tokens)
    # a page-level sanity check on the first measure of the source
    assert tokens[:5] == ["5", "3", "4", "6", "5"]


def test_dense_page_has_no_invented_accidentals(dense):
    """The source has no key signature; any '#' is a mis-read octave dot."""
    assert "#" not in dense["text"]
    assert "b" not in "".join(_tokens(dense["text"]))


def test_dense_page_marks_octaves(dense):
    wrapped = [t for t in _tokens(dense["text"]) if "【" in t or "(" in t]
    assert len(wrapped) >= 60, len(wrapped)


def test_dense_page_flags_low_confidence(dense):
    reasons = {r for item in dense["low_confidence"] for r in item["reasons"]}
    assert reasons, "dense page must report what it is unsure about"
    assert "key_defaulted" in reasons
    assert dense["low_confidence"][0].get("reasons")


def test_dense_page_parses(dense):
    score = parse_number_text(dense["text"])
    assert score.voices[0].notes


def test_runner_check_command():
    ok, why = runner.check()
    assert ok, why


# ---------------------------------------------------------------------------
# adapter: the subprocess boundary the web layer actually uses
# ---------------------------------------------------------------------------


def test_engine_adapter_runs_the_subprocess():
    engine = JianpuEngine()
    assert engine.available()
    result = engine.recognize((SAMPLES / "twinkle.jianpu.png").read_bytes(),
                              filename="twinkle.jianpu.png")
    assert result.notation == "jianpu"
    assert result.text.strip().startswith("1=C")
    assert result.engine == "jianpu"
    assert not result.partial


def test_engine_adapter_survives_broken_text(tmp_path):
    """A runner that emits junk must still yield an *editable* text result."""
    engine = JianpuEngine(command=f"{sys.executable} -c "
                          "\"import sys;print('%%% not number text')\"")
    result = engine.recognize(_FIXTURE_BYTES, filename="beams.png")
    assert result.text
    assert result.partial
    assert any("解析失败" in w for w in result.warnings)
