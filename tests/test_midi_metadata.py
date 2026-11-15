"""v3 P0: MIDI voice metadata survives the parser (M5).

The melody picker needs instrument identity (program), channel and note-on
velocity; before v3 the MIDI parser threw all three away. These tests pin the
new fields, their defaults (old constructors must keep working) and the
"channel 9 stays dropped" rule.
"""
from __future__ import annotations

import dataclasses
import struct

from engine.model import Note, Score, Voice
from engine.parsing.midi import parse
from engine.score import normalize


# --------------------------------------------------------------------------
# minimal SMF writer (no external dependency; one format-1 file)
# --------------------------------------------------------------------------
def _vlq(n: int) -> bytes:
    out = bytearray([n & 0x7F])
    n >>= 7
    while n:
        out.insert(0, (n & 0x7F) | 0x80)
        n >>= 7
    return bytes(out)


def _track(events: list[bytes]) -> bytes:
    """events: list of raw event bytes already including delta time."""
    body = b"".join(events) + b"\x00\xff\x2f\x00"
    return b"MTrk" + struct.pack(">I", len(body)) + body


def _meta(delta: int, mtype: int, payload: bytes) -> bytes:
    return _vlq(delta) + bytes([0xFF, mtype]) + _vlq(len(payload)) + payload


def _name(delta: int, text: str) -> bytes:
    return _meta(delta, 0x03, text.encode("utf-8"))


def _program(delta: int, channel: int, program: int) -> bytes:
    return _vlq(delta) + bytes([0xC0 | channel, program])


def _on(delta: int, channel: int, pitch: int, vel: int) -> bytes:
    return _vlq(delta) + bytes([0x90 | channel, pitch, vel])


def _off(delta: int, channel: int, pitch: int) -> bytes:
    return _vlq(delta) + bytes([0x80 | channel, pitch, 0])


def _smf(tracks: list[bytes], ppq: int = 480) -> bytes:
    header = b"MThd" + struct.pack(">IHHH", 6, 1, len(tracks), ppq)
    return header + b"".join(tracks)


def _two_voice_midi() -> bytes:
    """track 0: flute (ch 0, program 73, vel 86); track 1: bass (ch 1, prog 32)."""
    flute = _track([
        _name(0, "Flute 1"),
        _program(0, 0, 73),
        _on(0, 0, 72, 86), _off(120, 0, 72),
        _on(0, 0, 74, 90), _off(120, 0, 74),
        _on(0, 0, 76, 82), _off(120, 0, 76),
    ])
    bass = _track([
        _name(0, "Synth Bass"),
        _program(0, 1, 32),
        _on(0, 1, 36, 100), _off(240, 1, 36),
        _on(0, 1, 38, 96), _off(240, 1, 38),
    ])
    return _smf([flute, bass])


def _drum_midi() -> bytes:
    drum = _track([
        _name(0, "DRUMS"),
        _program(0, 9, 0),
        _on(0, 9, 36, 110), _off(240, 9, 36),
        _on(0, 9, 38, 100), _off(240, 9, 38),
    ])
    lead = _track([
        _name(0, "Lead"),
        _program(0, 0, 80),
        _on(0, 0, 69, 90), _off(480, 0, 69),
    ])
    return _smf([drum, lead])


# --------------------------------------------------------------------------
# defaults: every old constructor keeps working
# --------------------------------------------------------------------------
def test_voice_metadata_defaults_keep_old_constructors_valid():
    v = Voice("melody")
    assert v.program is None and v.channel is None and v.is_drum is False
    v2 = Voice("melody", [Note(60, 0, 1)])
    assert v2.notes[0].midi == 60
    assert v2.program is None and v2.is_drum is False
    # old positional Note(midi, start, duration) keeps its meaning
    n = Note(64, 1.0, 0.5)
    assert (n.midi, n.start, n.duration) == (64, 1.0, 0.5)
    assert n.velocity == 80, "velocity must default to a musically neutral value"


def test_dataclasses_replace_and_namedtuple_style_copies_still_work():
    v = Voice("v", [Note(60, 0, 1)], program=73, channel=0, is_drum=False)
    clone = dataclasses.replace(v)
    assert clone.program == 73 and clone.notes[0].midi == 60
    n = dataclasses.replace(v.notes[0], velocity=100)
    assert n.velocity == 100


# --------------------------------------------------------------------------
# parser fills the new fields
# --------------------------------------------------------------------------
def test_parse_keeps_program_channel_and_velocity():
    score = parse(_two_voice_midi())
    assert [v.name for v in score.voices] == ["Flute 1", "Synth Bass"]
    flute, bass = score.voices
    assert flute.program == 73 and bass.program == 32
    assert flute.channel == 0 and bass.channel == 1
    assert flute.is_drum is False and bass.is_drum is False
    assert [n.velocity for n in flute.notes] == [86, 90, 82]
    assert [n.midi for n in flute.notes] == [72, 74, 76]
    # notes still carry the voice index so downstream code is unchanged
    assert all(n.voice_index == 0 for n in flute.notes)
    assert all(n.voice_index == 1 for n in bass.notes)


def test_parse_drops_channel9_tracks_but_keeps_pitched_ones():
    score = parse(_drum_midi())
    assert [v.name for v in score.voices] == ["Lead"], "drum track must not become a voice"
    assert score.voices[0].program == 80
    assert score.voices[0].channel == 0


def test_parse_defaults_when_file_has_no_program_change():
    """No program change -> program stays None; parser must not invent one."""
    trk = _track([
        _name(0, "Track 1"),
        _on(0, 0, 60, 64), _off(120, 0, 60),
    ])
    score = parse(_smf([trk]))
    assert score.voices[0].program is None
    assert score.voices[0].channel == 0
    assert score.voices[0].notes[0].velocity == 64


def test_normalize_preserves_metadata():
    score = parse(_two_voice_midi())
    normalize(score)
    assert [v.program for v in score.voices] == [73, 32]
    assert [n.velocity for n in score.voices[0].notes] == [86, 90, 82]
    assert all(n.id for n in score.voices[0].notes)
