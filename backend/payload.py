"""Unified Result v2 builder (``docs/v2/contracts.md`` §4).

One place builds the response for import/render/interchange/library/OMR/audio so
the frontend never has to deal with four different payload shapes.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict

from engine.jianpu import degree_of, from_score as jianpu_from_score, to_svg as jianpu_to_svg
from engine.keys import jianpu_tonic_pc
from engine.melody import melody_rests, voice_hints
from engine.model import Score
from engine.numbertab import number_tokens
from engine.pipeline import ConversionResult, Options, convert_score
from engine.score import copy_score, beats_per_measure
from engine.tabmeta import readable_tab, tab_parts
from engine.tabtext import format_tab_block
from engine.tables import CHROMATIC_POSITIONS, KEY_NAMES, note_name
from engine.transpose import key_label

SCHEMA = "harp-tab/v2"


def score_to_dict(score: Score) -> dict:
    return {
        "schema": "harp-score/v2",
        "title": score.title,
        "composer": score.composer,
        "fifths": score.fifths,
        "mode": score.mode,
        "meter": score.meter,
        "tempo": score.tempo,
        "pickup_beats": score.pickup_beats,
        "key_explicit": score.key_explicit,
        "time_explicit": score.time_explicit,
        "measures": [
            {"number": m.number, "start": m.start, "beats": m.beats,
             "pickup": m.pickup, "barline": m.barline, "ending": m.ending}
            for m in score.measures
        ],
        "voices": [
            {"name": v.name, "notes": [
                {"id": n.id, "midi": n.midi, "start": n.start,
                 "duration": n.duration, "measure": n.measure,
                 "voice_index": n.voice_index, "tie_to_next": n.tie_to_next,
                 "tie_from_prev": n.tie_from_prev, "is_rest": n.is_rest,
                 "confidence": n.confidence, "tuplet": n.tuplet}
                for n in v.notes
            ]}
            for v in score.voices
        ],
        "rests": [
            {"id": r.id, "midi": 0, "start": r.start, "duration": r.duration,
             "measure": r.measure, "is_rest": True}
            for r in score.rests
        ],
        "source": score.source,
        "warnings": list(score.warnings),
    }


def options_from_dict(data: dict | None) -> Options:
    d = data or {}
    return Options(
        backend=d.get("backend", "chromatic"),
        bend_level=d.get("bend_level", "L2"),
        overblow=bool(d.get("overblow", False)),
        harp_key_midi=d.get("harp_key_midi"),
        chosen_voice=d.get("chosen_voice"),
        include_accompaniment=bool(d.get("include_accompaniment", False)),
        transpose_semitones=int(d.get("transpose_semitones", 0) or 0),
        apply_key_adaptation=d.get("apply_key_adaptation"),
        suggest_adaptation=bool(d.get("suggest_adaptation", False)),
    )


def _result_id(score: Score, options: Options) -> str:
    raw = json.dumps({"score": score_to_dict(score),
                      "options": options.__dict__,
                      "v": "2026-11-06"},
                     ensure_ascii=False, sort_keys=True, default=str)
    return "sha256:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def _review_items(conv: ConversionResult) -> list[dict]:
    items: list[dict] = []
    for i, b in enumerate(conv.bends):
        items.append({"id": f"bend-{i}", "kind": "bend", "status": "pending",
                      "note_midi": b.note_midi, "tab": b.tab,
                      "technique": b.technique, "measure": b.measure,
                      "reason": f"需要弯音技巧（{b.technique}）"})
    for i, s in enumerate(conv.substitutions):
        items.append({"id": f"sub-{i}", "kind": "sub", "status": "pending",
                      "original_midi": s.original_midi,
                      "replaced_midi": s.replaced_midi,
                      "reason": s.reason, "measure": s.measure})
    for i, d in enumerate(conv.decompositions):
        items.append({"id": f"decomp-{i}", "kind": "decomp", "status": "accepted",
                      "action": d.action, "measure": d.measure,
                      "detail": d.detail})
    return items


def _measure_stats(score: Score, melody) -> tuple[int, int]:
    expected = {m.number: m.beats for m in score.measures}
    actual: dict[int, float] = {}
    for n in melody:
        actual[n.measure] = actual.get(n.measure, 0.0) + n.duration
    checked = len(expected)
    ok = 0
    for m, beats in expected.items():
        if abs(actual.get(m, 0.0) - beats) <= max(1e-6, beats * 0.02):
            ok += 1
    return checked, ok


def _build_jianpu(score: Score, conv: ConversionResult, tonic: int) -> dict:
    """Build the v2 jianpu IR + layout + SVG from the same melody as tabs."""
    try:
        from engine.jianpu import from_melody, layout, layout_all, to_svg
        # Jianpu uses 1=relative major for minor keys; score.fifths is the
        # key signature, so KEY_NAMES[fifths] is exactly the jianpu key.
        js = from_melody(
            conv.melody, tonic, title=score.title, composer=score.composer,
            key_label=KEY_NAMES.get(score.fifths, "C"), mode=score.mode,
            meter=score.meter, tempo=score.tempo, measures=score.measures,
            pickup_beats=score.pickup_beats)
        docs = layout_all(js)
        doc = docs[0]
        svg = to_svg(doc)
    except Exception as exc:
        return {"ir": None, "layout": None, "pages": [], "svg": None,
                "error": str(exc)}
    ir = {
        "title": js.title,
        "composer": js.composer,
        "tonic_pc": js.tonic_pc,
        "key_label": js.key_label,
        "mode": js.mode,
        "meter": js.meter,
        "tempo": js.tempo,
        "pickup_beats": js.pickup_beats,
        "ref_midi": js.ref_midi,
        "events": [asdict(e) for e in js.events],
        "warnings": list(js.warnings),
    }
    return {"ir": ir, "layout": doc, "pages": docs, "svg": svg, "error": None}

def score_from_dict(data: dict) -> Score:
    """Rebuild a ``Score`` from the v2 JSON shape (used by /api/render)."""
    from engine.model import Measure, Note, Voice

    score = Score(
        title=data.get("title", ""),
        composer=data.get("composer", ""),
        fifths=int(data.get("fifths", 0) or 0),
        mode=data.get("mode", "major"),
        meter=data.get("meter", "4/4"),
        tempo=int(data.get("tempo", 90) or 90),
        pickup_beats=float(data.get("pickup_beats", 0) or 0),
        source=dict(data.get("source") or {}),
        key_explicit=bool(data.get("key_explicit", False)),
        time_explicit=bool(data.get("time_explicit", False)),
        warnings=list(data.get("warnings") or []),
    )
    score.measures = [
        Measure(number=int(m.get("number", i + 1)),
                start=float(m.get("start", 0) or 0),
                beats=float(m.get("beats", 4) or 4),
                pickup=bool(m.get("pickup", False)),
                barline=m.get("barline", "single"),
                ending=int(m.get("ending", 0) or 0))
        for i, m in enumerate(data.get("measures") or [])
    ]
    for v in data.get("voices") or []:
        notes = [
            Note(midi=int(n.get("midi", 0)),
                 start=float(n.get("start", 0) or 0),
                 duration=float(n.get("duration", 1) or 1),
                 voice_index=int(n.get("voice_index", 0) or 0),
                 measure=int(n.get("measure", 0) or 0),
                 id=n.get("id", ""),
                 tie_to_next=bool(n.get("tie_to_next", False)),
                 tie_from_prev=bool(n.get("tie_from_prev", False)),
                 is_rest=bool(n.get("is_rest", False)),
                 confidence=float(n.get("confidence", 1) or 1),
                 tuplet=tuple(n["tuplet"]) if n.get("tuplet") else None)
            for n in (v.get("notes") or [])
        ]
        score.voices.append(Voice(v.get("name", "voice"), notes))
    score.rests = [
        Note(midi=0, start=float(r.get("start", 0) or 0),
             duration=float(r.get("duration", 1) or 1),
             measure=int(r.get("measure", 0) or 0),
             id=r.get("id", ""), is_rest=True)
        for r in (data.get("rests") or [])
    ]
    return score


def _target_key(opts: Options, conv: ConversionResult) -> str:
    if opts.harp_key:
        return str(opts.harp_key)
    if conv.harp_key_midi:
        return note_name(conv.harp_key_midi)[:-1]
    return "C"


def build_result(score: Score, options: Options | None = None, *,
                 source: dict | None = None) -> dict:
    opts = options or Options()
    work = copy_score(score)
    if not work.title and source and source.get("name"):
        work.title = str(source["name"]).rsplit(".", 1)[0][:80]
    conv = convert_score(work, opts)
    tonic = jianpu_tonic_pc(work.fifths, work.mode)
    numbers = number_tokens(conv.melody, tonic)
    readable = [readable_tab(t) for t in conv.tabs]
    positions = [tab_parts(t) for t in conv.tabs]
    measures = [n.measure for n in conv.melody]
    tab_text = format_tab_block(
        numbers=numbers, tabs=readable,
        number_measures=measures, tab_measures=measures,
        key_label=conv.key_label, harp_note=conv.harp_note,
        meta=work.meter, kind=opts.backend)
    # Canonical v2 text: preserves rhythm/bars and can be pasted back into the
    # interchange drawer. Kept separate from the v1 tab_text for one version.
    text_v2 = ""
    try:
        from engine.model import Voice as _Voice
        from engine.textmarks import format as _format_text
        fmt_score = Score(title=work.title, composer=work.composer,
                          fifths=work.fifths, mode=work.mode, meter=work.meter,
                          tempo=work.tempo, measures=work.measures,
                          pickup_beats=work.pickup_beats,
                          voices=[_Voice("melody", conv.melody)],
                          rests=melody_rests(work, conv.melody))
        text_v2 = _format_text(fmt_score, target="canonical", tabs=conv.tabs)
    except Exception as exc:
        work.warnings.append(f"v2 文本生成失败：{exc}")

    events = []
    for i, n in enumerate(conv.melody):
        degree, octv, acc = degree_of(n.midi, tonic, tonic_ref_midi=60 + tonic)
        flags = []
        if conv.tabs[i] is None:
            flags.append("unresolved")
        if any(b.note_midi == n.midi and b.tab == conv.tabs[i] for b in conv.bends):
            flags.append("bend")
        if any(s.replaced_midi == n.midi for s in conv.substitutions):
            flags.append("sub")
        events.append({
            "index": i, "event_id": n.id or f"e{i}", "kind": "note",
            "midi": n.midi, "degree": degree, "acc": acc, "oct": octv,
            "start": n.start,
            "beats": n.duration, "underlines": 0, "dashes": 0, "dots": 0,
            "tie": bool(n.tie_to_next), "tab": conv.tabs[i],
            "baseline_tab": CHROMATIC_POSITIONS.get(n.midi),
            "measure": n.measure, "flags": flags, "review_id": None,
            "confidence": n.confidence,
        })

    checked, ok = _measure_stats(work, conv.melody)
    lost: list[str] = []
    if not work.time_explicit:
        lost.append("缺少拍号，使用默认值")
    if not work.key_explicit:
        lost.append("缺少调号，使用默认值/自动检测")
    fidelity = {
        "pitch_exact": True,
        "rhythm_exact": True,
        "key_preserved": True,
        "lost": lost,
        "octave_shifts": sum(1 for d in conv.decompositions
                             if d.action == "octave_shift"),
        "substitutions": len(conv.substitutions),
        "bends": len(conv.bends),
        "measures_checked": checked,
        "measures_ok": ok,
    }
    # Textmarks carries its own fidelity report; expose it instead of claiming
    # exact rhythm for a 1-beat legacy tab.
    src_fid = work.source.get("fidelity") if isinstance(work.source, dict) else None
    if isinstance(src_fid, dict):
        for k in ("pitch_exact", "rhythm_exact", "key_preserved"):
            if k in src_fid:
                fidelity[k] = bool(src_fid[k])
        if src_fid.get("lost"):
            fidelity["lost"] = list(src_fid["lost"]) + [x for x in lost if x not in src_fid["lost"]]
        for k in ("octave_shifts", "substitutions", "bends"):
            if k in src_fid:
                fidelity[k] = src_fid[k]

    result = {
        "schema": SCHEMA,
        "result_id": _result_id(work, opts),
        "input": source or work.source or {"kind": "unknown"},
        "score": score_to_dict(work),
        # M6: ranked voice hints for the melody-voice dropdown (auto pick,
        # percussion/bass/accompaniment labels). Additive field; computed from
        # the same score the picker sees so UI order == pick_melody_voice().
        "voice_hints": voice_hints(work),
        "melody": [
            {"index": i, "event_id": n.id or f"e{i}", "midi": n.midi,
             "start": n.start, "duration": n.duration, "measure": n.measure,
             "tie": bool(n.tie_to_next), "confidence": n.confidence}
            for i, n in enumerate(conv.melody)
        ],
        "target": {
            "backend": opts.backend,
            "harp_key": _target_key(opts, conv),
            "harp_key_midi": conv.harp_key_midi,
            "position": int(opts.position or 1),
            "bend_level": opts.bend_level,
            "overblow": opts.overblow,
            "transpose_semitones": opts.transpose_semitones,
            "harp_note": conv.harp_note,
        },
        "events": events,
        "layers": {
            "jianpu": _build_jianpu(work, conv, tonic),
            "tab_text": tab_text,
            "text_v2": text_v2,
            "number_text": " ".join(numbers),
            "baseline_tab": [CHROMATIC_POSITIONS.get(n.midi) for n in conv.melody],
        },
        "fidelity": fidelity,
        "warnings": list(conv.warnings) + list(work.warnings),
        "suggestions": list(conv.suggestions),
        "reviews": _review_items(conv),
        # ---- v1 aliases for the existing frontend during migration ----
        "note_names": conv.note_names,
        "tabs": conv.tabs,
        "readable_tabs": readable,
        "positions": positions,
        "number_tokens": numbers,
        "bends": [asdict(b) for b in conv.bends],
        "substitutions": [asdict(s) for s in conv.substitutions],
        "decompositions": [asdict(d) for d in conv.decompositions],
        "key_label": conv.key_label,
        "harp_note": conv.harp_note,
        "chord_labels": [[s, label] for s, label in conv.chord_labels],
        "backend": conv.backend,
        "bend_level": conv.bend_level,
        "voice_count": len(work.voices),
        "tonic_pc": tonic,
    }
    return result
