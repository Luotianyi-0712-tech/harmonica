"""Pick the melody voice from an OMR score (P0, top-register staff heuristic).

The MusicXML parser names OMR voices ``{part}.{voice}[.s{staff}]`` (e.g.
``Piano.5.s2`` is part ``Piano``, voice 5, staff 2; ``Voice.1`` is staff 1).
Those names are structural, not semantic: on the user's 《岳人の歌》 page the
part called ``Voice`` is actually the piano left hand, while ``Piano.1`` is the
``Harm.`` melody.  "Most notes" therefore picks the accompaniment.

The heuristic implemented here is the one validated offline on five real scores
(see ``research/harp-omr-voice-guitar-2026-11-15.md``):

1. parse ``(part, staff)`` from every voice name; if any name does not follow
   the parser's format, fall back to the old "most notes" rule;
2. group voices by ``(part, staff)`` and drop groups with fewer than 25% of the
   largest group's pitched notes (tiny high fragments such as ``Piano.2`` with
   5 notes must not win);
3. choose the group with the highest mean pitched pitch (the top staff);
4. inside that group choose the voice with the most pitched notes.

An explicit ``chosen_voice`` always wins.  Scores with no pitched notes (or no
voices) fall back to the most notes / index 0 instead of raising, so a degraded
OMR payload still renders.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, replace

from ..model import Score, Voice

#: ``Piano.5.s2`` -> part "Piano", voice 5, staff 2; ``Voice.1`` -> staff 1.
#: ``.+?`` is non-greedy so a part name containing dots still leaves the last
#: ``.<digits>`` as the voice number.
VOICE_NAME_RE = re.compile(
    r"^(?P<part>.+?)\.(?P<voice>\d+)(?:\.s(?P<staff>\d+))?$")

#: A group must hold at least this share of the largest group's pitched notes.
FRAGMENT_RATIO = 0.25


@dataclass(frozen=True)
class _VoiceStats:
    index: int
    part: str
    staff: int
    pitched: int
    mean_pitch: float


@dataclass(frozen=True)
class _StaffGroup:
    part: str
    staff: int
    indexes: tuple[int, ...]
    pitched: int
    mean_pitch: float


def parse_voice_name(name: str) -> tuple[str, int] | None:
    """Return ``(part, staff)`` for a parser-style voice name, else ``None``."""
    match = VOICE_NAME_RE.match(name or "")
    if match is None:
        return None
    return match.group("part"), int(match.group("staff") or 1)


def _pitched(voice: Voice) -> list:
    return [note for note in voice.notes if not note.is_rest]


def _most_notes(score: Score) -> int:
    """Old behaviour, kept as the fallback for names/notes we cannot group."""
    if not score.voices:
        return 0
    return max(range(len(score.voices)),
               key=lambda i: len(score.voices[i].notes))


def _stats(score: Score) -> list[_VoiceStats] | None:
    out: list[_VoiceStats] = []
    for index, voice in enumerate(score.voices):
        parsed = parse_voice_name(voice.name)
        if parsed is None:
            return None
        pitched = _pitched(voice)
        mean = (sum(note.midi for note in pitched) / len(pitched)
                if pitched else 0.0)
        out.append(_VoiceStats(index=index, part=parsed[0], staff=parsed[1],
                               pitched=len(pitched), mean_pitch=mean))
    return out


def staff_group_indexes(score: Score, index: int) -> tuple[int, ...]:
    """All voices sharing ``(part, staff)`` with ``index`` (or just it)."""
    if not 0 <= index < len(score.voices):
        return ()
    parsed = parse_voice_name(score.voices[index].name)
    if parsed is None:
        return (index,)
    return tuple(i for i, voice in enumerate(score.voices)
                 if parse_voice_name(voice.name) == parsed)


def merge_selected_staff(score: Score, index: int) -> None:
    """Copy the other voices of the selected staff into the chosen voice.

    A staff can be split into several voices (``Piano.1`` melody plus a tiny
    ``Piano.2`` fragment, or a chordal top staff). The selector returns one
    representative index because the payload/UI contract is a single
    ``chosen_voice``; folding the sibling notes into that voice before
    ``extract_melody`` keeps the top-staff skyline complete without changing
    ``extract_melody`` or the payload shape.

    Only called on the automatic path; an explicit ``chosen_voice`` is left
    untouched. Notes are cloned (not shared) so the original voices stay valid.
    """
    group = staff_group_indexes(score, index)
    if len(group) <= 1:
        return
    target = score.voices[index]
    seen = {(round(note.start, 6), note.midi, round(note.duration, 6))
            for note in target.notes}
    for sibling_index in group:
        if sibling_index == index:
            continue
        for note in score.voices[sibling_index].notes:
            if note.is_rest:
                continue
            key = (round(note.start, 6), note.midi, round(note.duration, 6))
            if key in seen:
                continue
            seen.add(key)
            target.notes.append(replace(note, voice_index=index))
    target.notes.sort(key=lambda note: (note.start, note.midi))


def _groups(stats: list[_VoiceStats]) -> list[_StaffGroup]:
    buckets: dict[tuple[str, int], list[_VoiceStats]] = {}
    for item in stats:
        if item.pitched:
            buckets.setdefault((item.part, item.staff), []).append(item)
    groups: list[_StaffGroup] = []
    for (part, staff), items in buckets.items():
        pitched = sum(item.pitched for item in items)
        mean = (sum(item.mean_pitch * item.pitched for item in items) / pitched)
        groups.append(_StaffGroup(
            part=part, staff=staff,
            indexes=tuple(item.index for item in items),
            pitched=pitched, mean_pitch=mean))
    return groups


def select_melody_voice(score: Score, chosen_voice: int | None = None) -> int:
    """Return the index of the voice that most likely carries the melody.

    ``chosen_voice`` (when valid) is returned unchanged: a manual selection in
    the UI must never be overridden by the heuristic.
    """
    voices = score.voices
    if not voices:
        return 0
    if chosen_voice is not None and 0 <= chosen_voice < len(voices):
        return chosen_voice

    stats = _stats(score)
    if stats is None:
        return _most_notes(score)

    groups = _groups(stats)
    if not groups:
        return _most_notes(score)

    largest = max(group.pitched for group in groups)
    candidates = [group for group in groups
                  if group.pitched >= FRAGMENT_RATIO * largest]
    # Highest mean pitch wins; on a tie prefer the group with more notes, then
    # the lower staff / part order (stable output for equal-register scores).
    best = max(candidates, key=lambda group: (group.mean_pitch,
                                              group.pitched,
                                              -group.staff,
                                              group.part))
    # Inside the top staff, the melody voice is the one with most pitched notes.
    return max(best.indexes,
               key=lambda i: (stats[i].pitched, -stats[i].index))


__all__ = ["FRAGMENT_RATIO", "VOICE_NAME_RE", "parse_voice_name",
           "select_melody_voice", "staff_group_indexes",
           "merge_selected_staff"]
