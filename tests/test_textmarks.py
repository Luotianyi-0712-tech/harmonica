"""Textmarks v2 grammar and round-trip tests."""
import time

import pytest

from engine.model import Note, Score, Voice
from engine.textmarks import TextmarkError, format, parse, parse_block


def test_legacy_tab_preserves_pitch_but_marks_rhythm_lost():
    s = parse("1b 2d 3d-2 4b | 5d 6b 7d 8b")
    assert [n.midi for n in s.voices[0].notes] == [60, 67, 69, 72, 77, 79, 83, 88]
    assert len(s.measures) == 2
    fid = s.source["fidelity"]
    assert fid["pitch_exact"] is True
    assert fid["rhythm_exact"] is False
    assert any("1 拍" in x or "每音" in x for x in fid["lost"])


def test_v2_dual_block_rhythm_and_header():
    text = (
        "#harp v2 key=G mode=major meter=3/4 tempo=100 harp=chromatic\n"
        "数字谱：5_ 5_ 6 5 | 1- 7_ 6_ 5_\n"
        "口琴指法：6↑ 6↑ 7↓ 6↑ | 8↓ 7↓ 6↓ 6↑"
    )
    s = parse(text)
    assert s.fifths == 1 and s.meter == "3/4" and s.tempo == 100
    assert len(s.voices[0].notes) == 8
    assert s.voices[0].notes[0].duration == 0.5
    assert s.voices[0].notes[4].duration == 2.0
    assert s.measures[0].beats == 3
    assert s.source["fidelity"]["rhythm_exact"] is True


def test_marks_long_note_and_ties():
    s = parse("#harp v2 key=C mode=major meter=4/4\n数字谱：4B～～～ 5D")
    assert s.voices[0].notes[0].duration == 4.0
    assert s.voices[0].notes[1].start == 4.0


def test_number_only_and_octave_base_c4():
    s = parse("#harp v2 key=C mode=major meter=4/4\n数字谱：1 2 3 4 5 6 7 【1】")
    assert [n.midi for n in s.voices[0].notes] == [60, 62, 64, 65, 67, 69, 71, 72]


def test_malformed_reports_token():
    with pytest.raises(TextmarkError) as exc:
        parse("5_ 9x")
    assert "9x" in str(exc.value)


def test_format_canonical_distinguishes_rows():
    s = Score(meter="4/4", voices=[Voice("m", [Note(60, 0, 1), Note(62, 1, 1)])])
    text = format(s, target="canonical", tabs=["1B", "1D"])
    lines = text.splitlines()
    assert lines[0].startswith("#harp v2")
    assert lines[1].startswith("数字谱：")
    assert "1B" not in lines[1]
    assert lines[2].startswith("口琴指法：")
    assert "1B" in lines[2]


def test_roundtrip_through_format():
    s = parse("#harp v2 key=C mode=major meter=4/4\n数字谱：5_ 5_ 6 5 | 1- 7_ 6_ 5_")
    text = format(s)
    s2 = parse(text)
    assert len(s.voices[0].notes) == len(s2.voices[0].notes)
    for a, b in zip(s.voices[0].notes, s2.voices[0].notes):
        assert a.midi == b.midi
        assert a.start == b.start
        assert a.duration == b.duration


def test_long_text_is_linear_enough():
    body = " ".join(["5_ 5_ 6 5 | 1- 7_ 6_ 5_ |"] * 200)
    text = "#harp v2 key=C mode=major meter=4/4\n数字谱：" + body
    t = time.time()
    s = parse(text)
    assert len(s.voices[0].notes) >= 200
    assert time.time() - t < 2.0
