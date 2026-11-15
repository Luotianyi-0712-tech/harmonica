"""P0: OMR melody voice selection (top-register staff heuristic).

These tests are deliberately engine-free: they build ``Score`` objects with the
voice names the MusicXML parser produces (``Piano.5.s2``, ``Voice.1``) and
assert the chosen index. No homr/oemer subprocess is involved.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine.model import Note, Score, Voice  # noqa: E402
from engine.omr.voice_select import select_melody_voice  # noqa: E402


def _voice(name: str, midi: int, count: int) -> Voice:
    return Voice(name, [
        Note(midi=midi, start=float(i), duration=1.0) for i in range(count)
    ])


def _rest_voice(name: str, count: int) -> Voice:
    return Voice(name, [
        Note(midi=0, start=float(i), duration=1.0, is_rest=True)
        for i in range(count)
    ])


def _yuejin_like() -> Score:
    """The 4 voices measured on the user's 《岳人の歌》 page.

    ``Voice.1`` has the most notes but is the piano left hand; ``Piano.1`` is
    the Harm. melody in the top staff.
    """
    return Score(meter="4/4", voices=[
        _voice("Piano.5.s2", 66, 86),   # piano RH / middle register
        _voice("Piano.1", 78, 70),      # Harm. melody (top staff)
        _voice("Voice.1", 48, 103),     # piano LH / bass -- current default
        _voice("Voice.2", 42, 16),      # lower bass voice
    ])


def test_yuejin_like_score_picks_the_top_staff_melody():
    # current max(notes) picks index 2; the top-register staff is index 1
    assert select_melody_voice(_yuejin_like()) == 1


def test_staff_suffix_is_parsed_and_staff_2_is_not_the_top_staff():
    score = Score(meter="4/4", voices=[
        _voice("Piano.5.s2", 66, 86),   # staff 2
        _voice("Piano.1", 78, 70),      # staff 1
    ])
    assert select_melody_voice(score) == 1


def test_tiny_high_fragment_group_is_filtered_out():
    """cwmrhondda-like: a 5-note high voice must not beat the real top staff."""
    score = Score(meter="4/4", voices=[
        _voice("Piano.1", 72, 228),     # top staff chord bed (Soprano+Alto)
        _voice("Piano.2", 76, 5),       # tiny high fragment
        _voice("Piano.5.s2", 51, 200),  # bass staff
    ])
    assert select_melody_voice(score) == 0


def test_explicit_chosen_voice_always_wins():
    score = _yuejin_like()
    assert select_melody_voice(score, chosen_voice=2) == 2
    assert select_melody_voice(score, chosen_voice=0) == 0
    assert select_melody_voice(score, chosen_voice=3) == 3


def test_invalid_chosen_voice_falls_back_to_auto():
    score = _yuejin_like()
    assert select_melody_voice(score, chosen_voice=99) == 1
    assert select_melody_voice(score, chosen_voice=-1) == 1


def test_unparseable_names_fall_back_to_most_notes():
    score = Score(meter="4/4", voices=[
        _voice("melody", 80, 10),
        _voice("bass", 40, 100),
    ])
    assert select_melody_voice(score) == 1


def test_no_pitched_notes_falls_back_to_most_notes_without_crashing():
    score = Score(meter="4/4", voices=[
        _rest_voice("Piano.1", 3),
        _rest_voice("Piano.5.s2", 7),
    ])
    assert select_melody_voice(score) == 1


def test_single_group_uses_the_most_notes_inside_it():
    score = Score(meter="4/4", voices=[
        _voice("Piano.1", 72, 10),
        _voice("Piano.2", 72, 20),      # same part/staff group
    ])
    assert select_melody_voice(score) == 1


def test_empty_score_returns_zero_instead_of_raising():
    assert select_melody_voice(Score(meter="4/4")) == 0


def test_mean_pitch_uses_pitched_notes_only():
    """A rest-heavy melody must not be pushed below a low accompaniment."""
    melody = Voice("Piano.1", [
        *[Note(midi=80, start=float(i), duration=1.0) for i in range(20)],
        *[Note(midi=0, start=float(20 + i), duration=1.0, is_rest=True)
          for i in range(10)],
    ])
    bass = _voice("Piano.5.s2", 40, 50)
    assert select_melody_voice(Score(meter="4/4", voices=[melody, bass])) == 0


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))


def test_merge_selected_staff_folds_the_fragment_into_the_representative():
    from engine.omr.voice_select import merge_selected_staff

    score = Score(meter="4/4", voices=[
        _voice("Piano.1", 72, 20),
        _voice("Piano.2", 76, 2),       # same staff, two higher notes
        _voice("Piano.5.s2", 48, 30),   # other staff
    ])
    chosen = select_melody_voice(score)
    assert chosen == 0
    before = len(score.voices[0].notes)
    merge_selected_staff(score, chosen)
    assert len(score.voices[0].notes) == before + 2
    assert max(n.midi for n in score.voices[0].notes) == 76
    assert all(n.voice_index == 0 for n in score.voices[0].notes)
    # sibling voices are kept (payload/UI contract); no cross-staff leak
    assert len(score.voices[1].notes) == 2
    assert len(score.voices[2].notes) == 30


def test_merge_is_a_noop_for_a_single_voice_staff():
    from engine.omr.voice_select import merge_selected_staff

    score = _yuejin_like()
    chosen = select_melody_voice(score)
    before = len(score.voices[chosen].notes)
    merge_selected_staff(score, chosen)
    assert len(score.voices[chosen].notes) == before
