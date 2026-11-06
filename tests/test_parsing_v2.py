"""v2 parser tests: tempo/6-8/drums/overlap, MusicXML tempo/tuplet/grace/pickup."""
import struct

import pytest

from engine.model import ERR_FORMAT, EngineError
from engine.parsing import parse_input
from engine.score import normalize
from helpers import abc, midi_bytes


def test_midi_tempo_and_6_8_measures():
    raw = midi_bytes([[(60, 0, 720, 0), (62, 720, 720, 0),
                       (64, 1440, 720, 0), (65, 2160, 720, 0)]],
                     ppq=480, fifths=2, meter=(6, 8))
    score = parse_input(raw, "midi")
    assert score.meter == "6/8"
    assert score.fifths == 2
    assert score.tempo == 120
    assert score.key_explicit and score.time_explicit
    normalize(score)
    assert [m.beats for m in score.measures] == [3, 3]
    assert [n.measure for n in score.voices[0].notes] == [1, 1, 2, 2]


def test_midi_overlapping_same_pitch_closes_both():
    # two note-ons on the same (channel, pitch) before either note-off
    raw = midi_bytes([[(60, 0, 480, 0), (60, 0, 960, 0)]], ppq=480)
    score = parse_input(raw, "midi")
    notes = score.voices[0].notes
    assert len(notes) == 2
    assert sorted(round(n.duration, 2) for n in notes) == [1.0, 2.0]


def test_midi_percussion_still_skipped():
    raw = midi_bytes([[(60, 0, 480, 0)], [(36, 0, 480, 9)]])
    score = parse_input(raw, "midi")
    assert len(score.voices) == 1


def _xml(body: str, attrs: str = "") -> bytes:
    return (f'<?xml version="1.0"?><score-partwise version="3.1">'
            f'<part-list><score-part id="P0"><part-name>V</part-name></score-part></part-list>'
            f'<part id="P0"><measure number="1">{attrs}{body}</measure></part>'
            f'</score-partwise>').encode()


def test_musicxml_tempo_and_tuplet():
    attrs = ('<attributes><divisions>3</divisions><key><fifths>0</fifths></key>'
             '<time><beats>4</beats><beat-type>4</beat-type></time></attributes>'
             '<direction><sound tempo="100"/></direction>')
    body = ('<note><pitch><step>C</step><octave>4</octave></pitch><duration>1</duration>'
            '<time-modification><actual-notes>3</actual-notes>'
            '<normal-notes>2</normal-notes></time-modification></note>')
    score = parse_input(_xml(body, attrs), "musicxml")
    assert score.tempo == 100
    assert score.voices[0].notes[0].tuplet == (3, 2)
    assert abs(score.voices[0].notes[0].duration - 1 / 3) < 1e-9


def test_musicxml_grace_does_not_advance():
    body = ('<note><grace/><pitch><step>B</step><octave>3</octave></pitch></note>'
            '<note><pitch><step>C</step><octave>4</octave></pitch>'
            '<duration>4</duration><voice>1</voice></note>')
    score = parse_input(_xml(body), "musicxml")
    notes = score.voices[0].notes
    assert len(notes) == 1
    assert notes[0].midi == 60 and notes[0].start == 0


def test_musicxml_pickup_beats():
    body = ('<note><pitch><step>C</step><octave>4</octave></pitch>'
            '<duration>4</duration><voice>1</voice></note>')
    score = parse_input(_xml(body, '<attributes><divisions>4</divisions></attributes>'),
                        "musicxml")
    assert score.pickup_beats == 1.0
    normalize(score)
    assert score.measures[0].pickup
    assert score.measures[0].beats == 1.0


def test_musicxml_tie_across_measure():
    xml = ('<?xml version="1.0"?><score-partwise version="3.1"><part-list>'
           '<score-part id="P0"><part-name>V</part-name></score-part></part-list>'
           '<part id="P0"><measure number="1"><attributes><divisions>4</divisions>'
           '<key><fifths>0</fifths></key></attributes>'
           '<note><pitch><step>C</step><octave>4</octave></pitch><duration>4</duration>'
           '<voice>1</voice><tie type="start"/></note></measure>'
           '<measure number="2"><note><pitch><step>C</step><octave>4</octave></pitch>'
           '<duration>4</duration><voice>1</voice><tie type="stop"/></note></measure>'
           '</part></score-partwise>').encode()
    score = parse_input(xml, "musicxml")
    notes = score.voices[0].notes
    assert len(notes) == 1
    assert notes[0].duration == 2.0
    assert notes[0].measure == 1


# ---------------------------------------------------------------------------
# Raw-MIDI builders for cases helpers.midi_bytes() cannot express (tempo
# values, meta events, truncation, distinct overlap onsets).
# ---------------------------------------------------------------------------

def _vlq(value: int) -> bytes:
    groups = []
    while True:
        groups.append(value & 0x7F)
        value >>= 7
        if not value:
            break
    out = bytearray(reversed(groups))
    for i in range(len(out) - 1):
        out[i] |= 0x80
    return bytes(out)


def _chunk(payload: bytes) -> bytes:
    return b"MTrk" + struct.pack(">I", len(payload)) + payload


def _smf(tracks: list[bytes], ppq: int = 480) -> bytes:
    return (b"MThd" + struct.pack(">IHHH", 6, 1, len(tracks), ppq)
            + b"".join(tracks))


def _conductor(tempos=(500000,), meter=(4, 4)) -> bytes:
    body = bytearray()
    for uspq in tempos:
        body += bytes([0, 0xFF, 0x51, 3]) + int(uspq).to_bytes(3, "big")
    num, den = meter
    body += bytes([0, 0xFF, 0x58, 4, num, {1: 0, 2: 1, 4: 2, 8: 3, 16: 4}[den],
                   0x18, 0x08])
    body += bytes([0, 0xFF, 0x2F, 0])
    return _chunk(bytes(body))


def _note_track(events: list[tuple[int, bytes]]) -> bytes:
    body = bytearray()
    for delta, event in events:
        body += _vlq(delta) + event
    body += bytes([0, 0xFF, 0x2F, 0])
    return _chunk(bytes(body))


def _single_note() -> bytes:
    return _note_track([(0, bytes([0x90, 60, 0x60])),
                        (480, bytes([0x80, 60, 0]))])


def test_midi_3_8_and_2_2_measure_lengths():
    raw = midi_bytes([[(60, 0, 360, 0), (62, 360, 360, 0),
                       (64, 720, 360, 0), (65, 1080, 360, 0)]],
                     ppq=480, meter=(3, 8))
    score = parse_input(raw, "midi")
    normalize(score)
    assert score.meter == "3/8"
    assert [m.beats for m in score.measures] == [1.5, 1.5]
    assert [n.measure for n in score.voices[0].notes] == [1, 1, 2, 2]

    raw = midi_bytes([[(60, 0, 480, 0), (62, 1920, 480, 0)]],
                     ppq=480, meter=(2, 2))
    score = parse_input(raw, "midi")
    normalize(score)
    assert score.meter == "2/2"
    assert [m.beats for m in score.measures] == [4.0, 4.0]
    assert [n.measure for n in score.voices[0].notes] == [1, 2]


def test_midi_reads_tempo_and_warns_on_multiple():
    raw = _smf([_conductor(tempos=(666667,)), _single_note()])
    assert parse_input(raw, "midi").tempo == 90

    raw = _smf([_conductor(tempos=(666667, 500000)), _single_note()])
    score = parse_input(raw, "midi")
    assert score.tempo == 90
    assert any("tempo" in w for w in score.warnings)


def test_midi_program_does_not_become_track_name():
    raw = _smf([_conductor(),
                _note_track([(0, bytes([0xFF, 0x04, 0x01, 0x00])),
                             (0, bytes([0x90, 60, 0x60])),
                             (480, bytes([0x80, 60, 0]))])])
    score = parse_input(raw, "midi")
    assert score.voices[0].name == "track 2"


def test_midi_truncated_events_raise_format():
    # note-on with no velocity byte
    with pytest.raises(EngineError) as exc:
        parse_input(_smf([_chunk(b"\x00\x90\x3c")]), "midi")
    assert exc.value.code == ERR_FORMAT

    # meta event whose declared length runs past the track body
    with pytest.raises(EngineError) as exc:
        parse_input(_smf([_chunk(b"\x00\xff\x51\x03\x07")]), "midi")
    assert exc.value.code == ERR_FORMAT


def test_midi_same_pitch_overlap_uses_fifo():
    # Two note-ons of the same pitch; the first note-off closes the first note.
    raw = _smf([_conductor(), _note_track([
        (0, bytes([0x90, 60, 0x60])),
        (240, bytes([0x90, 60, 0x60])),
        (240, bytes([0x80, 60, 0x00])),
        (480, bytes([0x80, 60, 0x00])),
    ])])
    notes = parse_input(raw, "midi").voices[0].notes
    assert [(n.start, n.duration) for n in notes] == [(0.0, 1.0), (0.5, 1.5)]


NOTE4 = ('<note><pitch><step>C</step><octave>4</octave></pitch>'
         '<duration>16</duration><voice>1</voice></note>')
ATTRS4 = '<attributes><divisions>4</divisions></attributes>'


def test_musicxml_standard_metronome_path_and_sound_priority():
    metronome = ('<direction><direction-type><metronome><beat-unit>quarter</beat-unit>'
                 '<per-minute>132</per-minute></metronome></direction-type></direction>')
    score = parse_input(_xml(metronome + NOTE4, ATTRS4), "musicxml")
    assert score.tempo == 132

    both = ('<direction><sound tempo="144"/>'
            '<direction-type><metronome><per-minute>132</per-minute>'
            '</metronome></direction-type></direction>')
    score = parse_input(_xml(both + NOTE4, ATTRS4), "musicxml")
    assert score.tempo == 144


def test_musicxml_chord_tie_matches_same_pitch():
    xml = ('<?xml version="1.0"?><score-partwise version="3.1"><part-list>'
           '<score-part id="P0"><part-name>V</part-name></score-part></part-list>'
           '<part id="P0"><measure number="1"><attributes><divisions>4</divisions>'
           '</attributes><note><pitch><step>C</step><octave>4</octave></pitch>'
           '<duration>4</duration><voice>1</voice><tie type="start"/></note>'
           '<note><chord/><pitch><step>E</step><octave>4</octave></pitch>'
           '<duration>4</duration><voice>1</voice></note></measure>'
           '<measure number="2"><note><pitch><step>C</step><octave>4</octave></pitch>'
           '<duration>4</duration><voice>1</voice><tie type="stop"/></note>'
           '<note><chord/><pitch><step>E</step><octave>4</octave></pitch>'
           '<duration>4</duration><voice>1</voice></note></measure>'
           '</part></score-partwise>').encode()
    notes = parse_input(xml, "musicxml").voices[0].notes
    assert [(n.midi, n.start, n.duration, n.tie_to_next) for n in notes] == [
        (60, 0.0, 2.0, False),
        (64, 0.0, 1.0, False),
        (64, 1.0, 1.0, False),
    ]


def test_musicxml_repeat_ending_and_final_barline_marks():
    xml = ('<?xml version="1.0"?><score-partwise version="3.1"><part-list>'
           '<score-part id="P0"><part-name>V</part-name></score-part></part-list>'
           '<part id="P0"><measure number="1"><attributes><divisions>4</divisions>'
           '</attributes><note><pitch><step>C</step><octave>4</octave></pitch>'
           '<duration>16</duration><voice>1</voice></note>'
           '<barline location="right"><repeat direction="forward"/>'
           '<ending number="1" type="start"/></barline></measure>'
           '<measure number="2"><note><pitch><step>D</step><octave>4</octave></pitch>'
           '<duration>16</duration><voice>1</voice></note>'
           '<barline location="right"><bar-style>light-heavy</bar-style></barline>'
           '</measure></part></score-partwise>').encode()
    score = parse_input(xml, "musicxml")
    assert [(m.barline, m.ending) for m in score.measures] == [
        ("repeat_start", 1),
        ("end", 0),
    ]
    assert any("反复" in w for w in score.warnings)

    repeat_end = ('<barline location="right"><repeat direction="backward"/></barline>')
    score = parse_input(_xml(NOTE4 + repeat_end, ATTRS4), "musicxml")
    assert score.measures[0].barline == "repeat_end"


def test_abc_double_bar_counts_once_and_no_barline_fallback():
    score = parse_input(abc("X:1\nM:4/4\nL:1/4\nK:C", "c d | e f || g a"), "abc")
    assert [n.measure for n in score.voices[0].notes] == [1, 1, 2, 2, 3, 3]

    score = parse_input(abc("X:1\nM:4/4\nL:1/4\nK:C", "c d e f g a b c'"), "abc")
    assert [n.measure for n in score.voices[0].notes] == [1, 1, 1, 1, 2, 2, 2, 2]

    score = parse_input(abc("X:1\nM:3/4\nL:1/4\nK:C", "c d e f g a"), "abc")
    assert [n.measure for n in score.voices[0].notes] == [1, 1, 1, 2, 2, 2]


def test_abc_leading_repeat_does_not_shift_measure_numbers():
    score = parse_input(abc("X:1\nM:4/4\nL:1/4\nK:C", "|: c d | e f :|"), "abc")
    assert [n.measure for n in score.voices[0].notes] == [1, 1, 2, 2]


def test_parse_input_accepts_extension_aliases():
    raw = midi_bytes([[(60, 0, 480, 0)]])
    for fmt in ("mid", "MIDI"):
        assert parse_input(raw, fmt).voices[0].notes[0].midi == 60

    xml = _xml('<note><pitch><step>D</step><octave>4</octave></pitch>'
               '<duration>4</duration><voice>1</voice></note>')
    for fmt in ("xml", "musicxml", "MXL"):
        assert parse_input(xml, fmt).voices[0].notes[0].midi == 62
