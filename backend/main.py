"""FastAPI backend for the harmonica tab engine web app."""
from __future__ import annotations

import os
import sys
from dataclasses import asdict
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.export import export_midi
from engine.jianpu import from_score as jianpu_from_score
from engine.jianpu import to_svg as jianpu_to_svg
from engine.jianputext import event_token, parse_number_text
from engine.melody import extract_melody
from engine.model import EngineError, Note, Score, Voice
from engine.numbertab import number_tokens
from engine.omr import engine_status as omr_engine_status
from engine.omr import recognize as omr_recognize
from engine.parsing import parse_input
from engine.pipeline import Options, convert, convert_score
from engine.tabmeta import readable_tab, tab_parts
from engine.tabparse import parse_tab
from engine.tabtext import format_tab_block
from engine.tables import note_name
from engine.transpose import tonic_pc, transposed_key

_FMT_BY_EXT = {"musicxml": "musicxml", "xml": "musicxml",
               "mid": "midi", "midi": "midi", "abc": "abc"}
_BACKENDS = ("chromatic", "diatonic", "tremolo")

app = FastAPI(title="Harmonica Tab Engine API")
app.add_middleware(CORSMiddleware, allow_origins=["*"],
                   allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(EngineError)
async def _engine_error_handler(request, exc: EngineError):
    return JSONResponse(status_code=400,
                        content={"code": exc.code, "message": str(exc),
                                 "detail": exc.args[0] if exc.args else ""})


@app.exception_handler(HTTPException)
async def _http_error_handler(request, exc: HTTPException):
    if isinstance(exc.detail, dict):
        return JSONResponse(status_code=exc.status_code, content=exc.detail)
    return JSONResponse(status_code=exc.status_code,
                        content={"code": "ERR_HTTP", "message": str(exc.detail),
                                 "detail": ""})


@app.exception_handler(RequestValidationError)
async def _validation_error_handler(request, exc: RequestValidationError):
    first = exc.errors()[0] if exc.errors() else {}
    return JSONResponse(status_code=400,
                        content={"code": "ERR_VALIDATION",
                                 "message": f"请求参数错误：{first.get('loc', '')}",
                                 "detail": str(exc.errors()[:2])})


# --- v2 unified API -------------------------------------------------------
from backend.errors import install_error_handlers  # noqa: E402
from backend.routers.v2 import router as v2_router  # noqa: E402
from backend.routers.library import router as library_router  # noqa: E402
from backend.routers.score_sites import router as score_sites_router  # noqa: E402

install_error_handlers(app)
app.include_router(v2_router)
app.include_router(library_router)
app.include_router(score_sites_router)


def _opts(backend: str, bend_level: str, overblow: bool, harp_key_midi: int | None,
          chosen_voice: int | None, include_accompaniment: bool,
          transpose_semitones: int, apply_key_adaptation: str | None,
          suggest_adaptation: bool) -> Options:
    if backend not in _BACKENDS:
        raise HTTPException(status_code=400,
                            detail={"code": "ERR_FORMAT", "message": f"未知后端：{backend}",
                                    "detail": ""})
    return Options(backend=backend, bend_level=bend_level, overblow=overblow,
                   harp_key_midi=harp_key_midi, chosen_voice=chosen_voice,
                   include_accompaniment=include_accompaniment,
                   transpose_semitones=transpose_semitones,
                   apply_key_adaptation=apply_key_adaptation,
                   suggest_adaptation=suggest_adaptation)


def _tab_text_of(result) -> str:
    """Unified text-tab block for a ConversionResult (数字谱 + 口琴指法)."""
    melody = result.melody
    measures = [n.measure for n in melody]
    tabs = [readable_tab(t) for t in result.tabs]
    # tab lists are 1:1 with the melody for every backend; guard anyway so a
    # future mismatch degrades to a bar-less row instead of misaligning bars.
    tab_measures = measures if len(measures) == len(tabs) else None
    return format_tab_block(
        numbers=number_tokens(melody, tonic_pc_of(result)),
        tabs=tabs,
        number_measures=measures, tab_measures=tab_measures,
        key_label=result.key_label, harp_note=result.harp_note,
        meta=result.score.meter, kind=result.backend)


def _serialize(result) -> dict:
    melody = result.melody
    numbers = number_tokens(melody, tonic_pc_of(result))
    readable = [readable_tab(t) for t in result.tabs]
    return {
        "note_names": result.note_names,
        "tabs": result.tabs,
        "readable_tabs": readable,
        "positions": [tab_parts(t) for t in result.tabs],
        "number_tokens": numbers,
        "tab_text": _tab_text_of(result),
        "melody": [{"midi": n.midi, "start": n.start, "duration": n.duration,
                    "measure": n.measure} for n in melody],
        "bends": [asdict(b) for b in result.bends],
        "substitutions": [asdict(s) for s in result.substitutions],
        "decompositions": [asdict(d) for d in result.decompositions],
        "warnings": result.warnings,
        "suggestions": result.suggestions,
        "key_label": result.key_label,
        "harp_note": result.harp_note,
        "chord_labels": [[s, label] for s, label in result.chord_labels],
        "backend": result.backend,
        "bend_level": result.bend_level,
        "voice_count": len(result.score.voices),
        "tonic_pc": tonic_pc_of(result),
    }


def tonic_pc_of(result) -> int:
    return tonic_pc(result.fifths_out, result.score.mode)


async def _read_input(file: UploadFile | None, text: str | None,
                      fmt: str | None) -> tuple[bytes, str]:
    if file is not None:
        data = await file.read()
        resolved = fmt or _FMT_BY_EXT.get(
            (file.filename or "").rsplit(".", 1)[-1].lower())
        if resolved is None:
            raise HTTPException(status_code=400,
                                detail={"code": "ERR_FORMAT",
                                        "message": "无法识别文件格式，请指定 fmt", "detail": ""})
        return data, resolved
    if text is not None and text.strip():
        if fmt is None:
            raise HTTPException(status_code=400,
                                detail={"code": "ERR_FORMAT",
                                        "message": "文本输入必须指定 fmt", "detail": ""})
        return text.encode("utf-8"), fmt
    raise HTTPException(status_code=400,
                        detail={"code": "ERR_FORMAT",
                                "message": "请提供乐谱文件或文本", "detail": ""})


@app.post("/api/convert")
async def api_convert(
        file: UploadFile | None = File(None),
        text: str | None = Form(None),
        fmt: str | None = Form(None),
        backend: str = Form("chromatic"),
        bend_level: str = Form("L2"),
        overblow: bool = Form(False),
        harp_key_midi: int | None = Form(None),
        chosen_voice: int | None = Form(None),
        include_accompaniment: bool = Form(False),
        transpose_semitones: int = Form(0),
        apply_key_adaptation: str | None = Form(None),
        suggest_adaptation: bool = Form(False)):
    data, resolved_fmt = await _read_input(file, text, fmt)
    opts = _opts(backend, bend_level, overblow, harp_key_midi, chosen_voice,
                 include_accompaniment, transpose_semitones,
                 apply_key_adaptation, suggest_adaptation)
    return _serialize(convert(data, resolved_fmt, opts))


class TabRequest(BaseModel):
    text: str
    fmt: str = "auto"


@app.post("/api/parse-tab")
async def api_parse_tab(payload: TabRequest):
    notes = parse_tab(payload.text, payload.fmt)
    return {"notes": [asdict(n) for n in notes], "count": len(notes)}


class TabOptions(BaseModel):
    backend: str = "chromatic"
    bend_level: str = "L2"
    overblow: bool = False
    transpose_semitones: int = 0
    apply_key_adaptation: str | None = None
    suggest_adaptation: bool = False


class ConvertTabRequest(BaseModel):
    text: str
    fmt: str = "auto"
    options: TabOptions = TabOptions()


def _tab_score(payload: ConvertTabRequest) -> Score:
    notes = parse_tab(payload.text, payload.fmt)
    return Score(voices=[Voice("tab", [Note(midi=n.midi, start=n.start,
                                            duration=n.duration, measure=n.measure)
                                       for n in notes])])


def _tab_opts(o: TabOptions) -> Options:
    return _opts(o.backend, o.bend_level, o.overblow, None, None, False,
                 o.transpose_semitones, o.apply_key_adaptation,
                 o.suggest_adaptation)


@app.post("/api/convert-tab")
async def api_convert_tab(payload: ConvertTabRequest):
    return _serialize(convert_score(_tab_score(payload), _tab_opts(payload.options)))


@app.post("/api/midi-tab")
async def api_midi_tab(payload: ConvertTabRequest):
    result = convert_score(_tab_score(payload), _tab_opts(payload.options))
    return Response(export_midi(result.melody, fifths=result.score.fifths),
                    media_type="audio/midi",
                    headers={"Content-Disposition": "attachment; filename=result.mid"})


@app.post("/api/midi")
async def api_midi(
        file: UploadFile | None = File(None),
        text: str | None = Form(None),
        fmt: str | None = Form(None),
        backend: str = Form("chromatic"),
        bend_level: str = Form("L2"),
        overblow: bool = Form(False),
        harp_key_midi: int | None = Form(None),
        chosen_voice: int | None = Form(None),
        include_accompaniment: bool = Form(False),
        transpose_semitones: int = Form(0),
        apply_key_adaptation: str | None = Form(None),
        suggest_adaptation: bool = Form(False)):
    data, resolved_fmt = await _read_input(file, text, fmt)
    opts = _opts(backend, bend_level, overblow, harp_key_midi, chosen_voice,
                 include_accompaniment, transpose_semitones,
                 apply_key_adaptation, suggest_adaptation)
    result = convert(data, resolved_fmt, opts)
    return Response(export_midi(result.melody, fifths=result.score.fifths),
                    media_type="audio/midi",
                    headers={"Content-Disposition": "attachment; filename=result.mid"})


def _pretty(stem: str) -> str:
    return " ".join(w.capitalize() for w in stem.replace("-", "_").split("_"))


@app.get("/api/samples")
async def api_samples():
    examples = ROOT / "examples"
    out = []
    if examples.is_dir():
        for p in sorted(examples.iterdir()):
            ext = p.suffix.lower().lstrip(".")
            if ext in _FMT_BY_EXT:
                out.append({"id": p.stem, "title": _pretty(p.stem),
                            "format": _FMT_BY_EXT[ext], "filename": p.name})
    return {"samples": out}


# --- OMR: image/PDF -> MusicXML (staff) -> jianpu -------------------------

def _pick_voice(score, chosen_voice: int | None) -> int:
    """Select the melody voice consistently for melody + jianpu + MIDI.

    A user-chosen index wins; otherwise pick the voice with the most notes (the
    main line). This avoids extract_melody's "highest mean pitch" heuristic
    grabbing a tiny high-pitch voice on OMR output and desyncing the jianpu.
    """
    if chosen_voice is not None and chosen_voice >= 0:
        return min(chosen_voice, len(score.voices) - 1)
    return max(range(len(score.voices)),
               key=lambda i: len(score.voices[i].notes))


def _transpose_score(score, semitones: int):
    """Return a copy of ``score`` with every pitch and the key shifted.

    Movable-do jianpu keeps degree numbers under transposition (1 = tonic), but
    the key label, sounding pitches (note names) and any octave-dots that cross a
    boundary all update. This is the "调就是相加减" operation.
    """
    if not semitones:
        return score
    from dataclasses import replace as _replace

    new_score = _replace(score, fifths=transposed_key(score.fifths, semitones),
                         voices=[])
    for v in score.voices:
        notes = [_replace(n, midi=n.midi + semitones) for n in v.notes]
        new_score.voices.append(_replace(v, notes=notes))
    return new_score


def _align_text_rows(events, tabs: list[str]) -> tuple[list[str], list[str], list[int]]:
    """(number tokens, readable tab tokens, measures) aligned 1:1 over events.

    Rests in the jianpu IR get a '0' placeholder in the tab row so the two text
    lines stay column-aligned (the harmonica line never plays during a rest).
    The rest decision comes from the event itself — token strings may carry an
    accidental or octave wrap and must not be pattern-matched.
    """
    numbers: list[str] = []
    tab_row: list[str] = []
    measures: list[int] = []
    consumed = 0
    for e in events:
        if e.is_hold:
            continue
        numbers.append(event_token(e))
        measures.append(e.measure)
        if e.is_rest:
            tab_row.append("0")
            continue
        tab_row.append(tabs[consumed] if consumed < len(tabs) else "?")
        consumed += 1
    return numbers, tab_row, measures


def _score_payload(score, vi: int, tempo: int, semitones: int = 0,
                   include_accompaniment: bool = False, *,
                   backend: str = "chromatic", bend_level: str = "L2",
                   overblow: bool = False,
                   tonic_ref_base: int | None = None) -> dict:
    """Score -> jianpu + note names + melody + 口琴指法 text (the OMR payload).

    The harmonica mapping (default 12-hole C chromatic = 基准琴) and the jianpu
    IR are both display layers over the same melody; either may degrade alone
    without failing the request (see the degradation contract in AGENTS.md).
    """
    t = _transpose_score(score, semitones)
    melody = t.voices[vi].notes
    _, decomps = extract_melody(t, vi, include_accompaniment)
    payload = {
        "key_label": _key_label_of(t),
        "tonic_pc": tonic_pc(t.fifths, t.mode),
        "meter": t.meter,
        "semitones": semitones,
        "note_names": [note_name(n.midi) for n in melody],
        "melody": [{"midi": n.midi, "start": n.start, "duration": n.duration,
                    "measure": n.measure} for n in melody],
        "decompositions": [{"action": d.action, "measure": d.measure}
                           for d in decomps],
        "jianpu": None,
        "jianpu_svg": None,
        "tab_text": "",
        "tabs": [],
        "readable_tabs": [],
        "positions": [],
        "bends": [],
        "substitutions": [],
        "backend": backend,
        "harp_note": "",
        "warnings": [],
    }
    conv = None
    try:
        # The mapping stays on the melody line only (include_accompaniment=False):
        # the jianpu row is voice-only, and the tab row must stay column-aligned
        # with it. The request's accompaniment flag still drives extract_melody
        # above (decomposition notes).
        conv = convert_score(t, Options(
            backend=backend, bend_level=bend_level, overblow=overblow,
            chosen_voice=vi, include_accompaniment=False))
        payload["tabs"] = conv.tabs
        payload["readable_tabs"] = [readable_tab(tab) for tab in conv.tabs]
        payload["positions"] = [tab_parts(tab) for tab in conv.tabs]
        payload["bends"] = [asdict(b) for b in conv.bends]
        payload["substitutions"] = [asdict(s) for s in conv.substitutions]
        payload["harp_note"] = conv.harp_note
        payload["warnings"] += conv.warnings
    except Exception as exc:  # tab mapping is a display layer — keep going
        payload["warnings"].append(f"口琴指法生成失败：{exc}")

    try:
        # tonic_ref_base is the MIDI of a plain degree-1 in the C-aligned band
        # used by engine.numbertab (72 = C5): text row, jianpu rendering and the
        # 数字谱 parser are then exact inverses for every key.
        js = jianpu_from_score(t, vi, tempo=tempo, tonic_ref_midi=tonic_ref_base)
        payload["jianpu"] = {
            "title": js.title, "key_label": js.key_label, "meter": js.meter,
            "tempo": js.tempo,
            "events": [vars(e) for e in js.events],
            "warnings": js.warnings,
        }
        payload["jianpu_svg"] = jianpu_to_svg(js)
        if conv is not None:
            numbers, tab_row, measures = _align_text_rows(js.events, payload["readable_tabs"])
            payload["tab_text"] = format_tab_block(
                numbers=numbers, tabs=tab_row,
                number_measures=measures, tab_measures=measures,
                key_label=payload["key_label"], harp_note=payload["harp_note"],
                meta=f"{t.meter} · ♩={tempo}", kind=backend)
    except Exception as exc:  # degrade to staff-only, never fail the request
        payload["warnings"].append(f"简谱生成失败，已退化为钢琴谱：{exc}")
    return payload


def _omr_payload(musicxml: bytes, report, chosen_voice: int | None,
                 include_accompaniment: bool, tempo: int,
                 semitones: int = 0, *, backend: str = "chromatic",
                 bend_level: str = "L2", overblow: bool = False) -> dict:
    """Build the staff-notation OMR response: MusicXML + jianpu IR + SVG + text tab.

    Honours the degradation contract: if jianpu conversion fails we still return
    the recognised staff notation (MusicXML) and set ``jianpu`` to None so the UI
    can say "已退化为钢琴谱（未能生成简谱）".
    """
    score = parse_input(musicxml, "musicxml")
    vi = _pick_voice(score, chosen_voice)
    payload = _score_payload(score, vi, tempo, semitones, include_accompaniment,
                             backend=backend, bend_level=bend_level,
                             overblow=overblow, tonic_ref_base=72)
    jianpu_warnings = payload.get("warnings", [])
    payload.update({
        "engine": report.result.engine if report else "",
        "engine_version": report.result.engine_version if report else "",
        "attempted": report.attempted if report else [],
        "omr_errors": report.errors if report else [],
        "musicxml": musicxml.decode("utf-8", "replace"),
        "notation": "staff",
        "text": "",
        "voice_count": len(score.voices),
        "chosen_voice": vi,
        "warnings": list(score.warnings) + jianpu_warnings,
    })
    return payload


def _jianpu_payload(result, tempo: int, *, backend: str = "chromatic",
                    bend_level: str = "L2", overblow: bool = False) -> dict:
    """Build the 数字谱-image OMR response from the recognised text.

    The text is re-parsed into a Score, re-rendered (octave reference matches the
    数字谱 convention so text and SVG agree) and mapped to 口琴指法 like any
    other score.
    """
    score = parse_number_text(result.text)
    vi = 0
    payload = _score_payload(
        score, vi, tempo, 0, False, backend=backend, bend_level=bend_level,
        overblow=overblow, tonic_ref_base=72)
    payload.update({
        "engine": result.engine,
        "engine_version": result.engine_version,
        "attempted": [result.engine],
        "omr_errors": [],
        "musicxml": "",
        "notation": "jianpu",
        "text": result.text,
        "voice_count": len(score.voices),
        "chosen_voice": vi,
        "warnings": list(score.warnings) + list(result.warnings)
                    + payload.get("warnings", []),
    })
    return payload


def _key_label_of(score) -> str:
    from engine.transpose import key_label
    return key_label(score.fifths, score.mode)


@app.get("/api/omr/engines")
async def api_omr_engines():
    return {"engines": omr_engine_status()}


@app.post("/api/omr")
def api_omr(
        file: UploadFile = File(...),
        engine: str | None = Form(None),
        notation: str = Form("staff"),
        chosen_voice: int | None = Form(None),
        include_accompaniment: bool = Form(False),
        tempo: int = Form(90),
        backend: str = Form("chromatic"),
        bend_level: str = Form("L2"),
        overblow: bool = Form(False)):
    if backend not in _BACKENDS:
        raise HTTPException(status_code=400, detail={
            "code": "ERR_FORMAT", "message": f"未知后端：{backend}", "detail": ""})
    if notation not in ("staff", "jianpu"):
        raise HTTPException(status_code=400, detail={
            "code": "ERR_FORMAT", "message": f"未知记谱类型：{notation}", "detail": ""})
    data = file.file.read()
    pinned = engine or ("jianpu" if notation == "jianpu" else None)
    report = omr_recognize(data, filename=file.filename or "", engine=pinned)
    if not report.ok:
        jianpu_mode = notation == "jianpu" or (engine == "jianpu")
        raise HTTPException(status_code=422, detail={
            "code": "ERR_OMR",
            "message": ("简谱识别失败：未能从图片提取出数字谱文本" if jianpu_mode
                        else "乐谱识别失败：未能从图片提取出 MusicXML"),
            "detail": "; ".join(report.errors) or "all engines failed"})
    if report.result.notation == "jianpu" or report.result.text:
        payload = _jianpu_payload(report.result, tempo, backend=backend,
                                  bend_level=bend_level, overblow=overblow)
        if chosen_voice is not None and chosen_voice >= 0:
            payload["warnings"].append("简谱识别为单声部，已忽略所选声部")
        if include_accompaniment:
            payload["warnings"].append("简谱识别为单声部，已忽略「加入伴奏声部」")
        return payload
    payload = _omr_payload(report.result.musicxml, report, chosen_voice,
                           include_accompaniment, tempo,
                           backend=backend, bend_level=bend_level,
                           overblow=overblow)
    if notation == "jianpu":
        payload["warnings"].append(
            f"引擎 {report.result.engine} 只识别五线谱，已按五线谱处理（记谱类型：简谱 未生效）")
    return payload


class OmrTransposeRequest(BaseModel):
    musicxml: str = ""
    text: str = ""
    semitones: int = 0
    chosen_voice: int | None = None
    tempo: int = 90
    include_accompaniment: bool = False
    backend: str = "chromatic"
    bend_level: str = "L2"
    overblow: bool = False


@app.post("/api/omr/transpose")
async def api_omr_transpose(payload: OmrTransposeRequest):
    """Fast re-render at a different key — no OMR re-run.

    Takes the already-recognised MusicXML (staff mode) or 数字谱 text (jianpu
    mode) and a semitone offset, returns the transposed key label / note names /
    jianpu / 口琴指法 text so the UI can show the change.
    """
    if payload.text:
        score = parse_number_text(payload.text)
        vi = 0
        out = _score_payload(score, vi, payload.tempo, payload.semitones,
                             payload.include_accompaniment,
                             backend=payload.backend,
                             bend_level=payload.bend_level,
                             overblow=payload.overblow, tonic_ref_base=72)
        out["voice_count"] = len(score.voices)
        out["chosen_voice"] = vi
        out["warnings"] = list(score.warnings) + out.get("warnings", [])
        return out
    if not payload.musicxml:
        raise HTTPException(status_code=400, detail={
            "code": "ERR_FORMAT",
            "message": "需要 musicxml（五线谱）或 text（数字谱）之一", "detail": ""})
    score = parse_input(payload.musicxml.encode("utf-8"), "musicxml")
    vi = _pick_voice(score, payload.chosen_voice)
    out = _score_payload(score, vi, payload.tempo, payload.semitones,
                         payload.include_accompaniment,
                         backend=payload.backend, bend_level=payload.bend_level,
                         overblow=payload.overblow, tonic_ref_base=72)
    out["voice_count"] = len(score.voices)
    out["chosen_voice"] = vi
    return out


class OmrMidiRequest(BaseModel):
    musicxml: str = ""
    text: str = ""
    chosen_voice: int | None = None
    semitones: int = 0


@app.post("/api/omr/midi")
async def api_omr_midi(payload: OmrMidiRequest):
    if payload.text:
        score = parse_number_text(payload.text)
        vi = 0
    elif payload.musicxml:
        score = parse_input(payload.musicxml.encode("utf-8"), "musicxml")
        vi = _pick_voice(score, payload.chosen_voice)
    else:
        raise HTTPException(status_code=400, detail={
            "code": "ERR_FORMAT",
            "message": "需要 musicxml（五线谱）或 text（数字谱）之一", "detail": ""})
    t = _transpose_score(score, payload.semitones)
    return Response(export_midi(t.voices[vi].notes, fifths=t.fifths),
                    media_type="audio/midi",
                    headers={"Content-Disposition": "attachment; filename=score.mid"})


@app.on_event("startup")
def _warm_audio_engine():
    """Pay numba/basic-pitch warmup once, not on the first user request."""
    if os.environ.get("HARP_WARMUP", "1") == "0":
        return
    try:
        from backend.audio_service import warmup
        warmup()
    except Exception:
        pass


_examples_static = ROOT / "examples"
if _examples_static.is_dir():
    app.mount("/examples", StaticFiles(directory=str(_examples_static)), name="examples")

# Real harmonica sample sets used by the frontend preview player
# (see references/harmonica/*/manifest.json and tools/gen_sample_index.py).
# Mount every set directory with a manifest so adding a new recording set does
# not require editing this list (chromatic_real was added in the audio-quality
# pass).
_samples_root = ROOT / "references" / "harmonica"
if _samples_root.is_dir():
    for _d in sorted(_samples_root.iterdir()):
        if not _d.is_dir() or not (_d / "manifest.json").is_file():
            continue
        app.mount(f"/samples/{_d.name}", StaticFiles(directory=str(_d)),
                  name=f"samples-{_d.name}")

_dist = ROOT / "frontend" / "dist"
if _dist.is_dir():
    app.mount("/", StaticFiles(directory=str(_dist), html=True), name="static")
