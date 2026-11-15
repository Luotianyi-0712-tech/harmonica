"""Standard MIDI file (SMF) parser, type 0/1, PPQ timing (v2).

Adds tempo/time-signature/key-signature/track-name parsing, correct bar length
for 6/8, 3/8, 2/2, FIFO handling of overlapping same-pitch notes, and
explicit-key flags. The parser returns raw note times in quarter-note units;
``engine.score.normalize`` assigns the final measure table.
"""
from __future__ import annotations

import struct

from ..model import EngineError, Note, Score, Voice, ERR_FORMAT, ERR_NO_VOICES
from ..score import beats_per_measure


def _vlq(data: bytes, i: int) -> tuple[int, int]:
    v = 0
    while True:
        if i >= len(data):
            raise EngineError(ERR_FORMAT, "truncated MIDI variable-length quantity")
        b = data[i]
        i += 1
        v = (v << 7) | (b & 0x7F)
        if not (b & 0x80):
            return v, i


def _read32(data: bytes, i: int) -> int:
    if i + 4 > len(data):
        raise EngineError(ERR_FORMAT, "truncated MIDI chunk length")
    return struct.unpack_from(">I", data, i)[0]


def _read16(data: bytes, i: int) -> int:
    if i + 2 > len(data):
        raise EngineError(ERR_FORMAT, "truncated MIDI header")
    return struct.unpack_from(">H", data, i)[0]


def _need(data: bytes, i: int, n: int, what: str) -> None:
    if i + n > len(data):
        raise EngineError(ERR_FORMAT, f"truncated MIDI {what}")


def _tempo_to_bpm(uspq: int) -> int:
    if uspq <= 0:
        return 120
    return max(20, min(400, int(round(60_000_000 / uspq))))


def _log_meta(score: Score, kind: str) -> None:
    score.warnings.append(f"MIDI 含多个 {kind}，v2 暂用首个；后续变化未展开")


def parse(data: bytes) -> Score:
    if len(data) < 14 or data[:4] != b"MThd":
        raise EngineError(ERR_FORMAT, "not a MIDI file (missing MThd)")
    hdr_len = _read32(data, 4)
    if hdr_len < 6:
        raise EngineError(ERR_FORMAT, "bad MIDI header length")
    if 8 + hdr_len > len(data):
        raise EngineError(ERR_FORMAT, "truncated MIDI header")
    fmt, ntrks, division = struct.unpack_from(">HHH", data, 8)
    if division & 0x8000:
        raise EngineError(ERR_FORMAT, "SMPTE timing not supported")
    if division == 0:
        raise EngineError(ERR_FORMAT, "bad MIDI division (0 PPQ)")
    ppq = division
    off = 8 + hdr_len

    score = Score()
    score.source = {"kind": "midi"}
    tempo: int | None = None
    tempo_count = 0
    meter: str | None = None
    meter_count = 0
    key_fifths: int | None = None
    key_mode = "major"
    key_count = 0

    for trk in range(ntrks):
        if off + 8 > len(data):
            raise EngineError(ERR_FORMAT, "truncated MIDI track header")
        if data[off:off + 4] != b"MTrk":
            raise EngineError(ERR_FORMAT, f"bad MIDI track chunk at {off}")
        tlen = _read32(data, off + 4)
        body = data[off + 8: off + 8 + tlen]
        if len(body) < tlen:
            raise EngineError(ERR_FORMAT, "truncated MIDI track body")
        off += 8 + tlen

        t = 0
        running: int | None = None
        active: dict[tuple[int, int], list[tuple[int, int]]] = {}
        notes: list[tuple[int, float, float, int]] = []
        track_name = ""
        # v3 voice metadata: instrument program, first sounding channel, and
        # whether the track used the drum channel at all.
        program: int | None = None
        program_count = 0
        program_channel: int | None = None
        note_channels: set[int] = set()
        drum_notes = 0
        i = 0
        while i < len(body):
            delta, i = _vlq(body, i)
            t += delta
            if i >= len(body):
                raise EngineError(ERR_FORMAT, "truncated MIDI event (missing status)")
            status = body[i]

            if status == 0xFF:
                i += 1
                if i >= len(body):
                    raise EngineError(ERR_FORMAT, "truncated MIDI meta event")
                mtype = body[i]
                i += 1
                mlen, i = _vlq(body, i)
                _need(body, i, mlen, "meta event body")
                mdata = body[i:i + mlen]
                i += mlen
                if mtype == 0x2F:
                    break
                if mtype == 0x51 and len(mdata) >= 3:
                    tempo_count += 1
                    if tempo is None:
                        tempo = _tempo_to_bpm((mdata[0] << 16) | (mdata[1] << 8) | mdata[2])
                elif mtype == 0x58 and len(mdata) >= 2 and mdata[0] > 0:
                    meter_count += 1
                    if meter is None:
                        meter = f"{mdata[0]}/{2 ** mdata[1]}"
                elif mtype == 0x59 and len(mdata) >= 1:
                    key_count += 1
                    if key_fifths is None:
                        key_fifths = struct.unpack("b", mdata[:1])[0]
                        key_mode = "minor" if len(mdata) > 1 and mdata[1] == 1 else "major"
                elif mtype == 0x03 and not track_name:
                    track_name = mdata.decode("utf-8", "replace").replace("\x00", "").strip()
                elif mtype == 0x04:
                    # Instrument name is display text; Voice.name comes from the
                    # track name, so keep the normal ``track N`` fallback.
                    pass
                continue

            if status in (0xF0, 0xF7):
                i += 1
                slen, i = _vlq(body, i)
                _need(body, i, slen, "sysex event")
                i += slen
                continue
            if status >= 0xF0:
                # System realtime/other status bytes are not expected in SMF.
                i += 1
                continue

            if status & 0x80:
                running = status
                i += 1
            if running is None:
                raise EngineError(ERR_FORMAT, "missing MIDI running status")
            status = running
            etype = status & 0xF0
            chan = status & 0x0F

            if etype in (0x80, 0x90):
                _need(body, i, 2, "note event")
                note = body[i]
                vel = body[i + 1]
                i += 2
                if chan == 9:
                    drum_notes += 1
                    continue
                note_channels.add(chan)
                key = (chan, note)
                if etype == 0x90 and vel > 0:
                    active.setdefault(key, []).append((t, vel))
                else:
                    starts = active.get(key)
                    if starts:
                        # Same-pitch overlap: FIFO pairs the earliest note-on
                        # with the earliest note-off (a repeated strike's
                        # note-off normally ends the oldest sounding note).
                        st, on_vel = starts.pop(0)
                        if not starts:
                            active.pop(key, None)
                        notes.append((note, st / ppq, max(1, t - st) / ppq, on_vel))
            elif etype in (0xC0, 0xD0):
                _need(body, i, 1, "channel event")
                if etype == 0xC0:
                    program_count += 1
                    if program is None:
                        program = body[i]
                        program_channel = chan
                i += 1
            else:
                _need(body, i, 2, "channel event")
                i += 2

        # Close hanging notes at the end of the track. Keep the note-on
        # velocity so the melody picker can tell a lead line from a pad.
        for (chan, note), starts in active.items():
            for st, on_vel in starts:
                notes.append((note, st / ppq, max(1, t - st) / ppq, on_vel))

        if notes:
            channel = min(note_channels) if note_channels else program_channel
            v = Voice(name=track_name or f"track {trk + 1}",
                      program=program,
                      channel=channel,
                      is_drum=bool(drum_notes) and not notes)
            for midi, start, duration, vel in sorted(notes, key=lambda n: (n[1], n[0])):
                v.notes.append(Note(midi=midi, start=start, duration=duration,
                                    voice_index=len(score.voices),
                                    measure=0, velocity=vel))
            score.voices.append(v)
            if program_count > 1:
                score.warnings.append("MIDI 轨道含多个音色切换，暂用该轨首个音色")

    if not score.voices:
        raise EngineError(ERR_NO_VOICES, "file contains no notes")

    score.meter = meter or "4/4"
    score.fifths = key_fifths if key_fifths is not None else 0
    score.mode = key_mode
    score.tempo = tempo or 120
    score.key_explicit = key_fifths is not None
    score.time_explicit = meter is not None
    if tempo_count > 1:
        _log_meta(score, "tempo")
    if meter_count > 1:
        _log_meta(score, "拍号")
    if key_count > 1:
        _log_meta(score, "调号")

    # Approximate measure numbers; normalize will rebuild the real table.
    bar = beats_per_measure(score.meter)
    for v in score.voices:
        for n in v.notes:
            n.measure = int(n.start / bar) + 1
    return score
