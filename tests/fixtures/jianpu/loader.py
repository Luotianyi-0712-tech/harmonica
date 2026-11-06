"""Fixture loader for the jianpu M3 corpus (f01-f12).

Fixtures are deliberately data-only JSON so any renderer (this engine, an
independent HTML/CSS reference, or a future golden tool) can consume them.
"""
from __future__ import annotations

import json
from pathlib import Path

from engine.model import Note, Score, Voice
from engine.score import normalize

FIXTURE_DIR = Path(__file__).resolve().parent
FIXTURE_NAMES = [f"f{i:02d}" for i in range(1, 13)]


def fixture_path(name: str) -> Path:
    path = Path(name)
    if path.suffix != ".json":
        path = path.with_suffix(".json")
    if path.parent == Path("."):
        path = FIXTURE_DIR / path
    return path


def load(name: str) -> dict:
    return json.loads(fixture_path(name).read_text(encoding="utf-8"))


def load_all() -> dict[str, dict]:
    return {name: load(name) for name in FIXTURE_NAMES}


def cases(fixture: dict) -> list[dict]:
    """A fixture is either one case or a list of meter/key/minor cases."""
    return list(fixture.get("cases") or [fixture])


def _entries(case: dict) -> list[list]:
    generator = case.get("generator")
    if generator:
        pattern = generator.get("pattern") or []
        repeat = int(generator.get("repeat", 1))
        return [list(p) for _ in range(repeat) for p in pattern]
    return [list(e) for e in case.get("notes", [])]


def build_score(case: dict) -> Score:
    """Expand the compact ``[midi, beats]`` stream into a normalized Score.

    ``midi=None`` advances the clock without a note (a rest gap); a third value
    ``"tie"`` marks a tie to the next note of the same pitch.
    """
    notes: list[Note] = []
    position = 0.0
    previous: Note | None = None
    for entry in _entries(case):
        midi, beats = entry[0], float(entry[1])
        tie = len(entry) > 2 and entry[2] == "tie"
        if midi is None:
            position += beats
            previous = None
            continue
        note = Note(midi=int(midi), start=position, duration=beats,
                    tie_to_next=tie)
        if (previous is not None and previous.tie_to_next
                and previous.midi == note.midi
                and abs(previous.start + previous.duration - position) < 1e-9):
            note.tie_from_prev = True
        notes.append(note)
        previous = note
        position += beats
    score = Score(
        title=case.get("title", ""),
        composer=case.get("composer", ""),
        fifths=int(case.get("fifths", 0) or 0),
        mode=case.get("mode", "major"),
        meter=case.get("meter", "4/4"),
        tempo=int(case.get("tempo", 90) or 90),
        pickup_beats=float(case.get("pickup_beats", 0) or 0),
    )
    score.voices = [Voice("melody", notes)]
    normalize(score, fill_rests_enabled=False)
    for number, values in (case.get("measure_overrides") or {}).items():
        for measure in score.measures:
            if measure.number == int(number):
                for key, value in values.items():
                    setattr(measure, key, value)
    return score


def build_jianpu(case: dict):
    from engine.jianpu import from_score
    return from_score(build_score(case), 0, tempo=case.get("tempo", 90))
