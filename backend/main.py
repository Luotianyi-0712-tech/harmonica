"""FastAPI backend for the harmonica tab engine web app."""
from __future__ import annotations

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
from engine.melody import extract_melody
from engine.model import EngineError, Note, Score, Voice
from engine.numbertab import number_tokens
from engine.omr import engine_status as omr_engine_status
from engine.omr import recognize as omr_recognize
from engine.parsing import parse_input
from engine.pipeline import Options, convert, convert_score
from engine.tabparse import parse_tab
from engine.transpose import tonic_pc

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


def _serialize(result) -> dict:
    return {
        "note_names": result.note_names,
        "tabs": result.tabs,
        "number_tokens": number_tokens(result.melody, tonic_pc_of(result)),
        "melody": [{"midi": n.midi, "start": n.start, "duration": n.duration,
                    "measure": n.measure} for n in result.melody],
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

def _omr_payload(musicxml: bytes, report, chosen_voice: int | None,
                 include_accompaniment: bool, tempo: int) -> dict:
    """Build the OMR response: staff MusicXML + jianpu IR + SVG.

    Honours the degradation contract: if jianpu conversion fails we still return
    the recognised staff notation (MusicXML) and set ``jianpu`` to None so the UI
    can say "已识别为钢琴谱（未能生成简谱）".
    """
    score = parse_input(musicxml, "musicxml")
    melody, decomps = extract_melody(score, chosen_voice, include_accompaniment)
    payload = {
        "engine": report.result.engine if report.result else "",
        "engine_version": report.result.engine_version if report.result else "",
        "attempted": report.attempted,
        "omr_errors": report.errors,
        "musicxml": musicxml.decode("utf-8", "replace"),
        "voice_count": len(score.voices),
        "key_label": _key_label_of(score),
        "tonic_pc": tonic_pc(score.fifths, score.mode),
        "meter": score.meter,
        "warnings": list(score.warnings),
        "note_names": [n.midi for n in melody],
        "melody": [{"midi": n.midi, "start": n.start, "duration": n.duration,
                    "measure": n.measure} for n in melody],
        "decompositions": [{"action": d.action, "measure": d.measure}
                           for d in decomps],
        "jianpu": None,
        "jianpu_svg": None,
    }
    try:
        js = jianpu_from_score(score, chosen_voice or 0, tempo=tempo)
        payload["jianpu"] = {
            "title": js.title, "key_label": js.key_label, "meter": js.meter,
            "tempo": js.tempo,
            "events": [vars(e) for e in js.events],
            "warnings": js.warnings,
        }
        payload["jianpu_svg"] = jianpu_to_svg(js)
    except Exception as exc:  # degrade to staff-only, never fail the request
        payload["warnings"].append(f"简谱生成失败，已退化为钢琴谱：{exc}")
    return payload


def _key_label_of(score) -> str:
    from engine.transpose import key_label
    return key_label(score.fifths, score.mode)


@app.get("/api/omr/engines")
async def api_omr_engines():
    return {"engines": omr_engine_status()}


@app.post("/api/omr")
async def api_omr(
        file: UploadFile = File(...),
        engine: str | None = Form(None),
        chosen_voice: int | None = Form(None),
        include_accompaniment: bool = Form(False),
        tempo: int = Form(90)):
    data = await file.read()
    report = omr_recognize(data, filename=file.filename or "",
                           engine=engine or None)
    if not report.ok:
        raise HTTPException(status_code=422, detail={
            "code": "ERR_OMR",
            "message": "乐谱识别失败：未能从图片提取出 MusicXML",
            "detail": "; ".join(report.errors) or "all engines failed"})
    payload = _omr_payload(report.result.musicxml, report, chosen_voice,
                           include_accompaniment, tempo)
    return payload


class OmrMidiRequest(BaseModel):
    musicxml: str


@app.post("/api/omr/midi")
async def api_omr_midi(payload: OmrMidiRequest):
    score = parse_input(payload.musicxml.encode("utf-8"), "musicxml")
    melody, _ = extract_melody(score, None, False)
    return Response(export_midi(melody, fifths=score.fifths),
                    media_type="audio/midi",
                    headers={"Content-Disposition": "attachment; filename=score.mid"})


_examples_static = ROOT / "examples"
if _examples_static.is_dir():
    app.mount("/examples", StaticFiles(directory=str(_examples_static)), name="examples")

_dist = ROOT / "frontend" / "dist"
if _dist.is_dir():
    app.mount("/", StaticFiles(directory=str(_dist), html=True), name="static")
