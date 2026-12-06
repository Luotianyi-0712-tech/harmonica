"""OMR service: orchestration, correction loop, quality numbers (M7d).

``analyze`` runs the real recogniser (subprocess), so the jianpu case costs a few
seconds. The staff cases here use a fake engine-free path where possible.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.omr_service import (OmrServiceError, _measure_report,  # noqa: E402
                                 analyze, apply_patch, clear_cache, rerender)
from engine.model import Measure, Note, Score, Voice                     # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures" / "omr"
SAMPLES = ROOT / "tests" / "fixtures" / "repo-samples"

pytestmark = pytest.mark.skipif(
    not (SAMPLES / "twinkle.jianpu.png").exists(),
    reason="repository samples (tests/fixtures/repo-samples) are not present")


@pytest.fixture(autouse=True)
def _fresh_cache():
    clear_cache()
    yield
    clear_cache()


# ---------------------------------------------------------------------------
# measure accounting (the 0/29 vs 16/29 bug)
# ---------------------------------------------------------------------------


def _chordal_score() -> tuple[Score, list[Note]]:
    """Two bars of 4/4 where every melody note is also a 4-note chord."""
    score = Score(meter="4/4")
    score.measures = [Measure(number=1, start=0.0, beats=4.0),
                      Measure(number=2, start=4.0, beats=4.0)]
    notes: list[Note] = []
    for index in range(8):
        start = float(index)
        measure = 1 if index < 4 else 2
        for midi in (60, 64, 67, 72):
            notes.append(Note(midi=midi, start=start, duration=1.0,
                              measure=measure))
    score.voices = [Voice("chords", notes)]
    melody = [Note(midi=72, start=float(i), duration=1.0,
                   measure=1 if i < 4 else 2) for i in range(8)]
    return score, melody


def test_measure_report_uses_the_folded_melody_not_every_voice():
    score, melody = _chordal_score()
    report = _measure_report(score, melody)
    assert report["measures_checked"] == 2
    assert report["measures_ok"] == 2
    assert report["measures_covered_ok"] == 2
    # the naive "sum every note of every voice" reading is what produced 0/29
    naive = sum(n.duration for n in score.voices[0].notes if n.measure == 1)
    assert naive == 16.0


def test_fidelity_counts_every_bass_note_as_extra_beats_if_unfolded():
    """Regression for the 0/29 vs 16/29 report: the chord bed must not win."""
    score, melody = _chordal_score()
    naive = sum(n.duration for n in score.voices[0].notes)
    assert naive == 32.0                      # 8 onsets x 4 chord notes
    assert _measure_report(score, melody)["measures_ok"] == 2


def test_measure_report_flags_short_bars():
    """A gap is fine (rests fill it); an overlap means the bar is broken."""
    score = Score(meter="4/4")
    score.measures = [Measure(number=1, start=0.0, beats=4.0)]
    score.voices = [Voice("v", [Note(midi=60, start=0.0, duration=1.0,
                                     measure=1)])]
    # 1 note + 3 beats of inferred rest == a complete bar
    assert _measure_report(score, [score.voices[0].notes[0]])["measures_ok"] == 1
    # two overlapping 3-beat notes == 6 beats in a 4-beat bar
    overlap = [Note(midi=60, start=0.0, duration=3.0, measure=1),
               Note(midi=64, start=0.0, duration=3.0, measure=1)]
    assert _measure_report(score, overlap)["measures_ok"] == 0


# ---------------------------------------------------------------------------
# negative case: a cover must fail with something the user can act on
# ---------------------------------------------------------------------------


def test_cover_page_is_rejected_with_an_actionable_error():
    cover = SAMPLES / "cwmrhondda.png"
    if not cover.exists():
        pytest.skip("cover sample missing")
    with pytest.raises(OmrServiceError) as excinfo:
        analyze(cover.read_bytes(), cover.name)
    error = excinfo.value
    assert error.code == "ERR_OMR"
    assert error.status == 422
    assert "六线谱" not in error.message
    assert error.message and error.detail


def test_blank_page_is_rejected():
    with pytest.raises(OmrServiceError) as excinfo:
        analyze((FIXTURES / "blank.png").read_bytes(), "blank.png")
    assert excinfo.value.code == "ERR_OMR"


def test_tab_page_is_rejected_with_guidance():
    with pytest.raises(OmrServiceError) as excinfo:
        analyze((FIXTURES / "tab_6line.png").read_bytes(), "tab.png")
    error = excinfo.value
    assert "六线谱" in error.message
    assert "五线谱" in error.detail and "tab" in error.detail


def test_garbage_bytes_are_a_media_error():
    with pytest.raises(OmrServiceError) as excinfo:
        analyze(b"not an image", "x.png")
    assert excinfo.value.code == "ERR_MEDIA"
    assert excinfo.value.status == 415


# ---------------------------------------------------------------------------
# jianpu happy path + correction loop (no re-OCR)
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def twinkle_payload() -> dict:
    data = (SAMPLES / "twinkle.jianpu.png").read_bytes()
    return analyze(data, "twinkle.jianpu.png", use_cache=False)


def test_jianpu_payload_is_editable_and_complete(twinkle_payload):
    payload = twinkle_payload
    assert payload["notation"] == "jianpu"
    assert payload["editable"] is True
    assert payload["engine"] == "jianpu"
    assert payload["jianpu_text"].startswith("1=C")
    # the keys the UI needs are always present, even when empty
    for key in ("musicxml", "jianpu_text", "low_confidence", "melody"):
        assert key in payload
    assert len(payload["melody"]) == 14
    assert payload["score"]["meter"] == "4/4"
    assert payload["fidelity"]["measures_checked"] == 4
    assert payload["fidelity"]["measures_ok"] == 4


def test_cache_makes_the_second_call_instant(twinkle_payload):
    data = (SAMPLES / "twinkle.jianpu.png").read_bytes()
    first = analyze(data, "twinkle.jianpu.png")
    started = time.monotonic()
    again = analyze(data, "twinkle.jianpu.png")
    assert time.monotonic() - started < 0.5, "second call must hit the cache"
    assert again["jianpu_text"] == first["jianpu_text"] == twinkle_payload["jianpu_text"]


def test_rerender_after_editing_the_text_does_not_run_ocr(twinkle_payload):
    edited = twinkle_payload["jianpu_text"].replace("1 1 5 5", "1 2 3 4", 1)
    started = time.monotonic()
    payload = rerender(jianpu_text=edited)
    elapsed = time.monotonic() - started
    assert elapsed < 0.5, "re-render must not touch the recogniser"
    assert [n["midi"] for n in payload["melody"][:4]] == [72, 74, 76, 77]
    assert payload["fidelity"]["measures_ok"] == 4


def test_rerender_rejects_broken_text():
    with pytest.raises(OmrServiceError) as excinfo:
        rerender(jianpu_text="1=C 4/4 1 2 %%% 3")
    assert excinfo.value.code == "ERR_VALIDATION"


def test_apply_patch_moves_one_note(twinkle_payload):
    before = [n["midi"] for n in twinkle_payload["melody"]]
    patched = apply_patch(twinkle_payload, [{"index": 1, "midi": 79}])
    after = [n["midi"] for n in patched["melody"]]
    assert after[1] == 79
    assert after[0] == before[0] and after[2:] == before[2:]


def test_apply_patch_rejects_out_of_range():
    with pytest.raises(OmrServiceError) as excinfo:
        apply_patch({"score": {"measures": [], "voices": []},
                     "melody": [{"midi": 60}]}, [{"index": 5, "midi": 60}])
    assert excinfo.value.code == "ERR_VALIDATION"


def test_degraded_payload_keeps_the_source_artifacts():
    """A parse failure must still hand back the MusicXML for download/editing."""
    from backend.omr_service import _empty_payload

    payload = _empty_payload(engine="homr", notation="staff", page=2, pages=3,
                             warnings=["boom"], partial=True,
                             musicxml="<score-partwise/>", text="")
    assert payload["partial"] is True
    assert payload["musicxml"] == "<score-partwise/>"
    assert payload["jianpu_text"] == ""
    assert payload["low_confidence"] == []
    assert payload["score"] is None
    assert payload["editable"] is True


def test_guitar_octave_mode_shifts_to_sounding_pitch(twinkle_payload):
    payload = rerender(jianpu_text=twinkle_payload["jianpu_text"],
                       source_instrument="guitar", octave_mode="sounding")
    assert payload["melody"][0]["midi"] == twinkle_payload["melody"][0]["midi"] - 12
    assert any("高八度" in w for w in payload["warnings"])


def test_capo_transposes_up(twinkle_payload):
    payload = rerender(jianpu_text=twinkle_payload["jianpu_text"],
                       source_instrument="guitar", capo=2)
    assert payload["melody"][0]["midi"] == twinkle_payload["melody"][0]["midi"] + 2


# ---------------------------------------------------------------------------
# P0: default melody voice selection (top-register staff, not "most notes")
# ---------------------------------------------------------------------------


def _voice(name: str, midi: int, count: int) -> Voice:
    return Voice(name, [
        Note(midi=midi, start=float(i), duration=1.0) for i in range(count)
    ])


def _yuejin_like_score() -> Score:
    """Same shape as the user's page: Voice.1 is the bass with most notes."""
    return Score(meter="4/4", voices=[
        _voice("Piano.5.s2", 66, 86),
        _voice("Piano.1", 78, 70),      # Harm. melody, top staff
        _voice("Voice.1", 48, 103),     # piano LH, current max-notes winner
        _voice("Voice.2", 42, 16),
    ])


def test_score_payload_auto_selects_the_top_staff_voice():
    from backend.omr_service import _score_payload

    payload = _score_payload(_yuejin_like_score(), engine="homr",
                             notation="staff", page=1, pages=1,
                             warnings=[], partial=False)
    assert payload["chosen_voice"] == 1
    assert payload["score"]["voices"][1]["name"] == "Piano.1"
    melody = [n["midi"] for n in payload["melody"]]
    assert melody and sum(melody) / len(melody) >= 70


def test_score_payload_keeps_explicit_chosen_voice():
    from backend.omr_service import _score_payload

    payload = _score_payload(_yuejin_like_score(), engine="homr",
                             notation="staff", page=1, pages=1,
                             warnings=[], partial=False, chosen_voice=2)
    assert payload["chosen_voice"] == 2
    melody = [n["midi"] for n in payload["melody"]]
    assert melody and sum(melody) / len(melody) < 55


def test_score_payload_falls_back_when_names_are_unparseable():
    from backend.omr_service import _score_payload

    score = Score(meter="4/4", voices=[
        _voice("melody", 80, 10),
        _voice("bass", 40, 100),
    ])
    payload = _score_payload(score, engine="homr", notation="staff",
                             page=1, pages=1, warnings=[], partial=False)
    assert payload["chosen_voice"] == 1  # old max-notes fallback


def _cwmrhondda_like_score() -> Score:
    return Score(meter="4/4", voices=[
        _voice("Piano.1", 72, 228),     # top staff chord bed
        _voice("Piano.2", 76, 5),       # tiny fragment on the same staff
        _voice("Piano.5.s2", 51, 200),  # bass staff
    ])


def test_score_payload_merges_sibling_voices_on_the_top_staff():
    from backend.omr_service import _score_payload

    payload = _score_payload(_cwmrhondda_like_score(), engine="homr",
                             notation="staff", page=1, pages=1,
                             warnings=[], partial=False)
    assert payload["chosen_voice"] == 0
    # 228 top-staff notes + the 5-note fragment folded into Piano.1
    assert len(payload["score"]["voices"][0]["notes"]) == 233
    assert max(n["midi"] for n in payload["melody"]) == 76


def test_score_payload_does_not_merge_when_user_picked_a_voice():
    from backend.omr_service import _score_payload

    payload = _score_payload(_cwmrhondda_like_score(), engine="homr",
                             notation="staff", page=1, pages=1,
                             warnings=[], partial=False, chosen_voice=2)
    assert payload["chosen_voice"] == 2
    assert len(payload["score"]["voices"][0]["notes"]) == 228
    melody = [n["midi"] for n in payload["melody"]]
    assert melody and sum(melody) / len(melody) < 55
