"""v2 parser tests: tempo/6-8/drums/overlap, MusicXML tempo/tuplet/grace/pickup."""
from engine.parsing import parse_input
from engine.score import normalize
from helpers import midi_bytes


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
