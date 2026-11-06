"""Standard MIDI file (SMF) parser, type 0/1, PPQ timing."""
from __future__ import annotations

import struct

from ..model import EngineError, Note, Score, Voice, ERR_FORMAT, ERR_NO_VOICES


def _vlq(data: bytes, i: int) -> tuple[int, int]:
    v = 0
    while True:
        b = data[i]
        i += 1
        v = (v << 7) | (b & 0x7F)
        if not (b & 0x80):
            return v, i


def _read32(data: bytes, i: int) -> int:
    return struct.unpack_from(">I", data, i)[0]


def parse(data: bytes) -> Score:
    if data[:4] != b"MThd":
        raise EngineError(ERR_FORMAT, "not a MIDI file (missing MThd)")
    hdr_len = _read32(data, 4)
    fmt, ntrks, division = struct.unpack_from(">HHH", data, 8)
    if division & 0x8000:
        raise EngineError(ERR_FORMAT, "SMPTE timing not supported")
    ppq = max(1, division)
    off = 8 + hdr_len
    score = Score()
    key_fifths = None
    meter = None

    for trk in range(ntrks):
        if data[off:off + 4] != b"MTrk":
            raise EngineError(ERR_FORMAT, "bad track chunk")
        tlen = _read32(data, off + 4)
        body = data[off + 8: off + 8 + tlen]
        off += 8 + tlen
        t = 0
        running = None
        onsets: dict[tuple[int, int], int] = {}
        notes: list[tuple[int, float, float]] = []
        i = 0
        while i < len(body):
            delta, i = _vlq(body, i)
            t += delta
            if i >= len(body):
                break
            s = body[i]
            if s == 0xFF:
                i += 1
                mtype = body[i]
                i += 1
                mlen, i = _vlq(body, i)
                mdata = body[i:i + mlen]
                i += mlen
                if mtype == 0x2F:
                    break
                if mtype == 0x59 and key_fifths is None and mdata:
                    key_fifths = struct.unpack("b", mdata[:1])[0]
                if mtype == 0x58 and meter is None and len(mdata) >= 2:
                    meter = f"{mdata[0]}/{2 ** mdata[1]}"
            elif s in (0xF0, 0xF7):
                i += 1
                slen, i = _vlq(body, i)
                i += slen
            else:
                if s & 0x80:
                    running = s
                    i += 1
                if running is None:
                    break
                s = running
                etype = s & 0xF0
                chan = s & 0x0F
                if etype in (0x80, 0x90):
                    if i + 1 >= len(body):
                        break
                    note = body[i]
                    vel = body[i + 1]
                    i += 2
                    if chan == 9:
                        continue
                    if etype == 0x90 and vel > 0:
                        onsets[(chan, note)] = t
                    else:
                        st = onsets.pop((chan, note), None)
                        if st is not None:
                            notes.append((note, st / ppq, (t - st) / ppq))
                else:
                    i += 1 if etype in (0xC0, 0xD0) else 2

        if notes:
            beats_per_measure = 4.0
            if meter:
                beats_per_measure = float(meter.split("/")[0])
            v = Voice(name=f"track {trk}")
            for midi, start, duration in notes:
                v.notes.append(Note(midi=midi, start=start, duration=duration,
                                    voice_index=len(score.voices),
                                    measure=int(start // beats_per_measure) + 1))
            score.voices.append(v)

    if not score.voices:
        raise EngineError(ERR_NO_VOICES, "file contains no notes")
    score.fifths = key_fifths if key_fifths is not None else 0
    score.meter = meter or "4/4"
    return score
