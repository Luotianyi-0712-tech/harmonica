"""MIDI export: note stream -> SMF type 1 bytes."""
from __future__ import annotations

import struct

from .model import Note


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


def export_midi(notes: list[Note], ppq: int = 480, fifths: int = 0,
                meter: tuple[int, int] = (4, 4), tempo: int = 120) -> bytes:
    """Serialize a note stream to a Standard MIDI File (format 1)."""
    hdr = b"MThd" + struct.pack(">IHHH", 6, 1, 2, ppq)

    track0 = bytearray(b"MTrk")
    body = bytearray()
    uspq = int(60_000_000 / tempo)
    body += bytes([0x00, 0xFF, 0x51, 0x03, (uspq >> 16) & 0xFF,
                   (uspq >> 8) & 0xFF, uspq & 0xFF])
    body += bytes([0x00, 0xFF, 0x59, 0x02]) + struct.pack("bb", fifths, 0)
    nn, dd = meter
    dd = {1: 0, 2: 1, 4: 2, 8: 3, 16: 4}.get(dd, 2)
    body += bytes([0x00, 0xFF, 0x58, 0x04, nn, dd, 0x18, 0x08])
    body += bytes([0x00, 0xFF, 0x2F, 0x00])
    track0 += struct.pack(">I", len(body)) + bytes(body)

    track1 = bytearray(b"MTrk")
    body1 = bytearray()
    events: list[tuple[int, int, int, int]] = []
    for n in notes:
        t0 = int(round(n.start * ppq))
        t1 = int(round((n.start + n.duration) * ppq))
        events.append((t0, 0x90, n.midi, 0x60))
        events.append((max(t1, t0 + 1), 0x80, n.midi, 0x00))
    events.sort(key=lambda e: (e[0], e[1]))
    prev = 0
    for t, kind, midi, vel in events:
        body1 += _vlq(t - prev) + bytes([kind]) + bytes([midi, vel])
        prev = t
    body1 += bytes([0x00, 0xFF, 0x2F, 0x00])
    track1 += struct.pack(">I", len(body1)) + bytes(body1)

    return hdr + bytes(track0) + bytes(track1)
