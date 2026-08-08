"""Fixtures and builders for engine tests."""
from __future__ import annotations

import struct

_STEP = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def midi_to_parts(midi: int) -> tuple[str, int, int]:
    step = _STEP[midi % 12]
    alter = 1 if step.endswith("#") else 0
    if alter:
        step = step[0]
    return step, alter, midi // 12 - 1


def musicxml(parts: list[list[tuple[int, float, float]]], fifths: int = 0,
             mode: str = "major", meter: str = "4/4", title: str = "Test") -> bytes:
    div = 4
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<score-partwise version="3.1">', '<part-list>']
    for i in range(len(parts)):
        lines.append(f'<score-part id="P{i}"><part-name>Voice {i + 1}</part-name></score-part>')
    lines.append('</part-list>')
    for i, notes in enumerate(parts):
        lines.append(f'<part id="P{i}">')
        lines.append(
            f'<measure number="1"><attributes><divisions>{div}</divisions>'
            f'<key><fifths>{fifths}</fifths><mode>{mode}</mode></key>'
            f'<time><beats>{meter.split("/")[0]}</beats>'
            f'<beat-type>{meter.split("/")[1]}</beat-type></time></attributes>')
        cur_start = None
        for midi, start, dur in sorted(notes, key=lambda x: (x[1], x[0])):
            chord = "<chord/>" if cur_start is not None and abs(start - cur_start) < 1e-9 else ""
            cur_start = start
            step, alter, octv = midi_to_parts(midi)
            lines.append(
                f'<note>{chord}<pitch><step>{step}</step><alter>{alter}</alter>'
                f'<octave>{octv}</octave></pitch>'
                f'<duration>{int(round(dur * div))}</duration><voice>1</voice></note>')
        lines.append('</measure></part>')
    lines.append('</score-partwise>')
    return "\n".join(lines).encode("utf-8")


def _vlq(v: int) -> bytes:
    groups = []
    while True:
        groups.append(v & 0x7F)
        v >>= 7
        if not v:
            break
    result = bytearray(reversed(groups))
    for i in range(len(result) - 1):
        result[i] |= 0x80
    return bytes(result)


def midi_bytes(tracks: list[list[tuple[int, int, int, int]]], ppq: int = 480,
               fifths: int = 0, meter: tuple[int, int] = (4, 4)) -> bytes:
    """tracks: list of (midi, start_ticks, dur_ticks, channel)."""
    hdr = b"MThd" + struct.pack(">IHHH", 6, 1, len(tracks) + 1, ppq)
    track0 = bytearray(b"MTrk")
    body = bytearray()
    body += bytes([0x00, 0xFF, 0x51, 0x03, 0x07, 0xA1, 0x20])
    body += bytes([0x00, 0xFF, 0x59, 0x02]) + struct.pack("bb", fifths, 0)
    nn, dd = meter
    dd = {1: 0, 2: 1, 4: 2, 8: 3, 16: 4}[dd]
    body += bytes([0x00, 0xFF, 0x58, 0x04, nn, dd, 0x18, 0x08])
    body += bytes([0x00, 0xFF, 0x2F, 0x00])
    track0 += struct.pack(">I", len(body)) + bytes(body)
    chunks = [bytes(track0)]
    for notes in tracks:
        trk = bytearray(b"MTrk")
        b2 = bytearray()
        events: list[tuple[int, int, int, int]] = []  # (tick, kind, n, v)
        for midi, start, dur, chan in notes:
            events.append((start, 0x90, midi, 0x60))
            events.append((start + dur, 0x80, midi, 0x00))
        events.sort(key=lambda e: (e[0], e[1]))
        prev_t = 0
        for t, kind, n, v in events:
            b2 += _vlq(t - prev_t) + bytes([kind | chan]) + bytes([n, v])
            prev_t = t
        b2 += bytes([0x00, 0xFF, 0x2F, 0x00])
        trk += struct.pack(">I", len(b2)) + bytes(b2)
        chunks.append(bytes(trk))
    return hdr + b"".join(chunks)


def abc(header: str, body: str) -> bytes:
    return (header + "\n" + body + "\n").encode("utf-8")


TWINKLE_C = [(60, 0, 1), (60, 1, 1), (67, 2, 1), (67, 3, 1), (69, 4, 1), (69, 5, 1),
             (67, 6, 2), (65, 8, 1), (65, 9, 1), (64, 10, 1), (64, 11, 1),
             (62, 12, 1), (62, 13, 1), (60, 14, 2)]
