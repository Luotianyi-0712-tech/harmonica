"""v3 P0: MIDI melody voice selection (M1/M2/M3/M6/M7).

Design notes:
* synthetic fixtures reproduce the two real failure modes (a high glockenspiel
  line out-scoring the real tune; a one-pitch guitar riff out-scoring a string
  melody) so the contract is testable without the 1.9 GB library;
* real-file cases are pinned against ``library.db`` and skipped when it is not
  available (CI), so the same suite still guards the shipped behaviour locally;
* no test asserts internal weights -- only selected voice, metadata, ordering
  and timing, per the plan's seam discipline.
"""
from __future__ import annotations

import pathlib
import sqlite3
import time

import pytest

from engine.melody import extract_melody, pick_melody_voice, voice_score, voice_hints
from engine.model import Note, Score, Voice
from engine.parsing import parse_input

LIBRARY_DB = pathlib.Path("/home/luo/harp-tab-data/library.db")
REAL_CASES = {
    "concert_band": ("pdmx:QmaGRjp42GG3opDv5K9aTpZoWKVryF9b8Xoh5pTH9CjAxh",
                     ("Flute 1", "Clarinet 3", "Trumpet 2", "Baritone Saxophone", "Trombone 2")),
    "local_ng4yu": ("local-midi:bc49bbc14fa90bd5", ("Strings",)),
}
needs_library = pytest.mark.skipif(not LIBRARY_DB.exists(), reason="library.db not available")


# --------------------------------------------------------------------------
# synthetic fixtures
# --------------------------------------------------------------------------
def _line(pitches, step, dur, voice_index=0, velocity=80):
    return [Note(p, round(i * step, 6), dur, voice_index=voice_index, velocity=velocity)
            for i, p in enumerate(pitches)]


def _repeat(values, n):
    return [values[i % len(values)] for i in range(n)]


def _bad_example_score() -> Score:
    """Glockenspiel (program 9, mean 92.8) vs the actual tune (program 73, mean 71.4).

    Numbers mirror the real concert-band file: 113 vs 75 notes, 0.61 vs 1.06
    quarter notes per note, 1.02 vs 0.68 notes per quarter.
    """
    mallet = Voice("Mallet Percussion", _line(_repeat([89, 91, 94, 96], 113), 0.98, 0.61),
                   program=9, channel=4)
    flute = Voice("Flute 1", _line(_repeat([70, 72, 65, 72, 74, 77, 75, 74], 75), 1.48, 1.06),
                  program=73, channel=0)
    clarinet = Voice("B♭ Clarinet 3",
                     _line(_repeat([70, 72, 65, 72, 74, 77, 75, 74], 75), 1.48, 1.06),
                     program=71, channel=2)
    s = Score()
    s.voices = [mallet, flute, clarinet]
    return s


def _riff_score() -> Score:
    """Muted-guitar riff (728 notes, 4 pitches, 0.08 qn) vs a string melody."""
    riff = Voice("Mtd Guita", _line(_repeat([51, 53, 56, 58], 728), 0.63, 0.08),
                 program=28, channel=5)
    strings_notes = []
    for i in range(166):
        p = 77 + (i % 12) // 2
        strings_notes.append(Note(p, round(i * 2.77, 6), 1.42, voice_index=1))
        if i % 3 == 0:                      # some double stops -> not perfectly mono
            strings_notes.append(Note(p - 7, round(i * 2.77, 6), 1.42, voice_index=1))
    strings = Voice("Strings", strings_notes, program=48, channel=3)
    s = Score()
    s.voices = [riff, strings]
    return s


def _twenty_voice_score() -> Score:
    """20 voices incl. three doubling families, for the timing contract."""
    voices = []
    for i in range(20):
        prog = 73 if i % 3 == 0 else 71 if i % 3 == 1 else 59
        base = 65 + (i % 5)
        voices.append(Voice(f"Instrument {i}", _line(_repeat([base, base + 2, base - 5], 75),
                                                    1.48, 1.06, voice_index=i), program=prog,
                            channel=i % 16))
    s = Score()
    s.voices = voices
    return s


# --------------------------------------------------------------------------
# M1/M2 style: high glockenspiel must not beat the real tune
# --------------------------------------------------------------------------
def test_mallet_percussion_does_not_win_by_register():
    s = _bad_example_score()
    picked = pick_melody_voice(s)
    assert s.voices[picked].name in ("Flute 1", "B♭ Clarinet 3")
    melody, _ = extract_melody(s)
    mean = sum(n.midi for n in melody) / len(melody)
    assert 65 <= mean <= 77, f"melody register must be the tune, not the glockenspiel: {mean}"


def test_mallet_name_and_program_both_penalised():
    mallet = Voice("Mallet Percussion", _line([89, 91, 94], 1.0, 0.6), program=9)
    flute = Voice("Flute 1", _line([70, 72, 74], 1.0, 1.0), program=73)
    s = Score()
    s.voices = [mallet, flute]
    assert pick_melody_voice(s) == 1


def test_voice_score_keeps_a_single_voice_public_api():
    """``voice_score(voice)`` stays callable without a score/context."""
    v = Voice("Flute 1", _line([70, 72], 1.0, 1.0), program=73)
    assert isinstance(voice_score(v), float)
    assert voice_score(v) == voice_score(v)


# --------------------------------------------------------------------------
# M1/M3 style: a repeated one-pitch riff must not beat a singable line
# --------------------------------------------------------------------------
def test_repeated_riff_does_not_win():
    s = _riff_score()
    picked = pick_melody_voice(s)
    assert s.voices[picked].name == "Strings"


def test_chord_collapse_semantics_unchanged():
    notes = [Note(60, 0, 1), Note(64, 0, 1), Note(67, 0, 1), Note(72, 1, 1)]
    s = Score()
    s.voices = [Voice("v", notes)]
    melody, decomps = extract_melody(s)
    assert [n.midi for n in melody] == [67, 72]
    assert any(d.action == "chord_collapsed" for d in decomps)


# --------------------------------------------------------------------------
# M6: chosen_voice always wins
# --------------------------------------------------------------------------
def test_chosen_voice_wins_even_for_percussion():
    s = _bad_example_score()
    assert pick_melody_voice(s, 0) == 0
    assert pick_melody_voice(s, 1) == 1
    melody, _ = extract_melody(s, 0)
    assert all(n.midi >= 89 for n in melody)


def test_chosen_voice_out_of_range_falls_back_to_auto():
    s = _riff_score()
    assert pick_melody_voice(s, 99) == pick_melody_voice(s)


def test_voice_hints_are_sorted_with_labels():
    s = _bad_example_score()
    hints = voice_hints(s)
    assert [h["name"] for h in hints][0] in ("Flute 1", "B♭ Clarinet 3")
    assert hints[0]["auto"] is True
    assert all(hints[i]["score"] >= hints[i + 1]["score"] for i in range(len(hints) - 1))
    by_name = {h["name"]: h for h in hints}
    assert "percussion" in by_name["Mallet Percussion"]["labels"]
    riff = Voice("Mtd Guita", _line(_repeat([51, 53], 40), 0.5, 0.08), program=28)
    bass = Voice("Bass", _line([36, 38], 1.0, 1.0), program=32)
    s2 = Score()
    s2.voices = [riff, bass]
    labels = {h["name"]: h["labels"] for h in voice_hints(s2)}
    assert "bass" in labels["Bass"]


# --------------------------------------------------------------------------
# M7: performance and pruning
# --------------------------------------------------------------------------
@pytest.mark.perf
def test_twenty_voice_selection_under_50ms():
    s = _twenty_voice_score()
    pick_melody_voice(s)  # warm up
    runs = []
    for _ in range(5):
        t = time.perf_counter()
        pick_melody_voice(s)
        runs.append((time.perf_counter() - t) * 1000)
    best = min(runs)
    assert best < 50, f"20-voice pick took {best:.1f} ms"


@pytest.mark.perf
def test_sixty_voices_do_not_explode():
    s = Score()
    voices = []
    for i in range(60):
        base = 40 + (i % 30)
        voices.append(Voice(f"V{i}", _line(_repeat([base, base + 2, base - 3], 60), 1.2, 0.9,
                                           voice_index=i), program=73, channel=i % 16))
    s.voices = voices
    t = time.perf_counter()
    pick_melody_voice(s)
    ms = (time.perf_counter() - t) * 1000
    assert ms < 150, f"60-voice pick took {ms:.1f} ms (pruning must keep it near-linear)"


# --------------------------------------------------------------------------
# M1/M2/M3: the two real bad cases
# --------------------------------------------------------------------------
def _load_bytes(piece_id: str) -> bytes:
    con = sqlite3.connect(f"file:{LIBRARY_DB}?immutable=1", uri=True, timeout=30)
    try:
        row = con.execute("SELECT data FROM files WHERE piece_id=? AND format='midi'",
                          (piece_id,)).fetchone()
    finally:
        con.close()
    assert row is not None, piece_id
    return row[0]


def _tune_block(notes) -> int:
    """Longest run of consecutive semitone intervals shared with the NG4YU tune."""
    canon = [70, 72, 65, 72, 74, 77, 75, 74, 70, 72, 65, 70, 72, 65, 72, 74, 77, 75, 74, 70]
    ref = [b - a for a, b in zip(canon, canon[1:])]
    ps = [n.midi for n in sorted(notes, key=lambda n: (n.start, n.midi))]
    iv = [b - a for a, b in zip(ps, ps[1:])]
    best = 0
    for i in range(len(iv)):
        for j in range(len(ref)):
            k = 0
            while i + k < len(iv) and j + k < len(ref) and iv[i + k] == ref[j + k]:
                k += 1
            best = max(best, k)
    return best


@needs_library
def test_real_concert_band_picks_the_tune_voice():
    score = parse_input(_load_bytes(REAL_CASES["concert_band"][0]), "midi")
    picked = pick_melody_voice(score)
    assert score.voices[picked].name in REAL_CASES["concert_band"][1]
    melody = extract_melody(score)[0]
    mean = sum(n.midi for n in melody) / len(melody)
    assert 65 <= mean <= 77, mean


@needs_library
def test_real_local_ng4yu_picks_strings_with_the_tune():
    score = parse_input(_load_bytes(REAL_CASES["local_ng4yu"][0]), "midi")
    picked = pick_melody_voice(score)
    assert score.voices[picked].name == "Strings"
    melody = extract_melody(score)[0]
    assert _tune_block(melody) >= 15


# --------------------------------------------------------------------------
# M6 (integration): the result payload exposes hints in the picker's order
# --------------------------------------------------------------------------
def test_copy_score_keeps_instrument_metadata():
    from engine.score import copy_score

    s = _bad_example_score()
    copied = copy_score(s)
    assert [v.program for v in copied.voices] == [9, 73, 71]
    assert [v.channel for v in copied.voices] == [4, 0, 2]
    assert all(v.is_drum is False for v in copied.voices)


def test_build_result_exposes_voice_hints_matching_the_picker():
    from backend.payload import build_result
    from engine.pipeline import Options

    s = _bad_example_score()
    picked = pick_melody_voice(s)
    result = build_result(s, Options(backend="chromatic"))
    hints = result["voice_hints"]
    assert hints, "voice_hints must be part of the v2 result payload"
    assert hints[0]["index"] == picked
    assert hints[0]["name"] == s.voices[picked].name
    assert hints[0]["auto"] is True
    assert sum(1 for h in hints if h["auto"]) == 1
    assert {h["index"] for h in hints} == {0, 1, 2}
    labels = {h["name"]: h["labels"] for h in hints}
    assert "percussion" in labels["Mallet Percussion"]


@needs_library
def test_real_concert_band_through_build_result_keeps_metadata_and_hints():
    """End-to-end (M2/M6): the v2 payload path copies the score before picking,
    so this guards the copy_score metadata fix that makes program priors real."""
    from backend.payload import build_result
    from engine.pipeline import Options

    score = parse_input(_load_bytes(REAL_CASES["concert_band"][0]), "midi")
    result = build_result(score, Options(backend="chromatic"))
    assert result["voice_hints"][0]["name"] in REAL_CASES["concert_band"][1]
    assert result["voice_hints"][0]["auto"] is True
    assert result["voice_hints"][0]["index"] == 0  # Flute 1
    assert result["voice_hints"][0]["program"] == 73, "program metadata must survive copy_score"
    mean = sum(n["midi"] for n in result["melody"]) / len(result["melody"])
    assert 65 <= mean <= 77, f"payload melody must be the tune, got mean {mean}"
