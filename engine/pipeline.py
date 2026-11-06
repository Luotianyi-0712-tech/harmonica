"""Seven-step conversion pipeline."""
from __future__ import annotations

from dataclasses import dataclass, field

from . import chromatic, diatonic, tremolo
from .melody import chord_labels, extract_melody
from .model import (BendPoint, DecompositionPoint, EngineError, Score,
                    SubstitutionPoint)
from .parsing import parse_input
from .tables import C4, KEY_NAMES, note_name
from .transpose import key_label, key_to_pc, suggest_key_adaptation, transposed_key
from .verify import verify


@dataclass
class Options:
    backend: str = "chromatic"
    bend_level: str = "L2"
    overblow: bool = False
    harp_key_midi: int | None = None
    chosen_voice: int | None = None
    include_accompaniment: bool = False
    transpose_semitones: int = 0
    apply_key_adaptation: str | None = None
    suggest_adaptation: bool = False
    # UI-facing context (the engine maps via harp_key_midi / apply_key_adaptation)
    harp_key: str | None = None
    position: int = 1


@dataclass
class ConversionResult:
    score: Score
    melody: list
    tabs: list
    note_names: list
    bends: list[BendPoint] = field(default_factory=list)
    substitutions: list[SubstitutionPoint] = field(default_factory=list)
    decompositions: list[DecompositionPoint] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)
    key_label: str = ""
    harp_note: str = ""
    chord_labels: list = field(default_factory=list)
    backend: str = ""
    harp_key_midi: int | None = None
    bend_level: str = "L2"
    overblow: bool = False
    fifths_out: int = 0


def convert(data: bytes, fmt: str, options: Options | None = None) -> ConversionResult:
    score = parse_input(data, fmt)
    return convert_score(score, options)


def convert_score(score: Score, options: Options | None = None) -> ConversionResult:
    opts = options or Options()
    melody, decomps = extract_melody(score, opts.chosen_voice, opts.include_accompaniment)

    original_midis = [n.midi for n in melody]
    if opts.transpose_semitones:
        for n in melody:
            n.midi += opts.transpose_semitones
    f_out = (transposed_key(score.fifths, opts.transpose_semitones)
             if opts.transpose_semitones else score.fifths)

    warnings = list(score.warnings)
    bends: list[BendPoint] = []
    subs: list[SubstitutionPoint] = []
    suggestions: list[str] = []

    root = C4
    if opts.apply_key_adaptation:
        root = 60 + key_to_pc(opts.apply_key_adaptation)

    if opts.backend == "chromatic":
        final, tabs, extra = chromatic.convert(melody)
        decomps += extra
        harp_note = "基准琴：12 孔 C 调半音阶"
    elif opts.backend == "diatonic":
        final, tabs, bends, extra, warn, unresolved = diatonic.convert(melody, opts, root)
        decomps += extra
        warnings += warn
        if unresolved or opts.suggest_adaptation:
            suggestions += suggest_key_adaptation(
                melody, opts.bend_level, opts.overblow, f_out, score.mode)
        if unresolved:
            diatonic.finish(melody, unresolved, opts, root,
                            final, tabs, bends, subs, decomps, warnings)
        harp_note = ("十孔 C 调（里希特），弯音等级 " + opts.bend_level
                     + (f"，按 {opts.apply_key_adaptation} 调琴照吹" if root != C4 else ""))
    elif opts.backend == "tremolo":
        final, tabs, subs, extra, warn = tremolo.convert(melody, opts, f_out, score.mode)
        decomps += extra
        warnings += warn
        harp_note = f"复音琴（{KEY_NAMES[f_out]} 调，双簧片）"
        if subs or any(t is None for t in tabs) or warn:
            suggestions.append(
                "旋律含半音，复音口琴需要改音；建议换 C/G 双面琴或改用半音阶口琴")
    else:
        raise EngineError("ERR_FORMAT", f"unknown backend: {opts.backend}")

    result = ConversionResult(
        score=score,
        melody=final,
        tabs=tabs,
        note_names=[note_name(n.midi) for n in final],
        bends=bends,
        substitutions=subs,
        decompositions=decomps,
        warnings=warnings,
        suggestions=suggestions,
        key_label=key_label(f_out, score.mode),
        harp_note=harp_note,
        chord_labels=chord_labels(score, final),
        backend=opts.backend,
        harp_key_midi=root if opts.backend in ("diatonic", "tremolo") else None,
        bend_level=opts.bend_level,
        overblow=opts.overblow,
        fifths_out=f_out,
    )
    if opts.transpose_semitones:
        violations = verify(result, original_midis, [n.midi for n in final],
                            opts.transpose_semitones)
    else:
        violations = verify(result, original_midis)
    for v in violations:
        result.warnings.append(f"不变式违规：{v}")
    return result
