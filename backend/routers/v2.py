"""v2 API router: import / interchange / render / export / jobs."""
from __future__ import annotations

import io
import json
from pathlib import Path

from fastapi import APIRouter, File, Form, UploadFile
from fastapi.responses import JSONResponse, Response

from engine.export import export_midi
from engine.jianpu import from_melody as jianpu_from_melody
from engine.jianpu import layout as jianpu_layout
from engine.jianpu import to_pdf as jianpu_to_pdf
from engine.jianpu import to_png as jianpu_to_png
from engine.jianpu import to_svg as jianpu_to_svg
from engine.keys import apply_detected_key, jianpu_tonic_pc
from engine.model import Score, Voice
from engine.parsing import detect_format, parse_input, parse_text
from engine.pipeline import Options, convert_score
from engine.score import copy_score, normalize, parse_meter
from engine.tables import KEY_NAMES

from backend.errors import ApiError
from backend.jobs import JOBS, Job
from backend.payload import build_result, options_from_dict, score_from_dict, score_to_dict

router = APIRouter(prefix="/api")

_EXT_FMT = {"mid": "midi", "midi": "midi", "xml": "musicxml",
            "musicxml": "musicxml", "abc": "abc", "mxl": "musicxml"}


def _fmt_for(filename: str, fmt: str, data: bytes) -> str:
    if fmt and fmt != "auto":
        return fmt
    ext = Path(filename or "").suffix.lower().lstrip(".")
    if ext in _EXT_FMT:
        return _EXT_FMT[ext]
    return detect_format(data)


def _normalize(score: Score, *, quantize: float | None = None) -> Score:
    normalize(score, fill_rests_enabled=True, quantize=quantize)
    apply_detected_key(score)
    return score


def _source(kind: str, name: str = "", license: str | None = None,
            url: str | None = None) -> dict:
    return {"kind": kind, "name": name, "license": license, "url": url}


@router.get("/health")
def health():
    from engine.omr import engine_status
    try:
        engines = engine_status()
    except Exception:
        engines = []
    return {"status": "ok", "schema": "harp-tab/v2", "engines": engines,
            "jobs": JOBS.stats()}


@router.post("/import")
async def api_import(
        file: UploadFile | None = File(None),
        text: str | None = Form(None),
        fmt: str = Form("auto"),
        options: str | None = Form(None)):
    opts = options_from_dict(json.loads(options) if options else {})
    if file is not None:
        data = await file.read()
        if not data:
            raise ApiError("ERR_FORMAT", 400, "文件为空")
        resolved = _fmt_for(file.filename or "", fmt, data)
        score = parse_input(data, resolved)
        if not score.title and file.filename:
            score.title = Path(file.filename).stem
        src = _source(resolved, file.filename or "")
    elif text and text.strip():
        resolved = fmt if fmt != "auto" else "auto"
        score = parse_text(text, resolved)
        src = _source("text", resolved)
    else:
        raise ApiError("ERR_FORMAT", 400, "请提供乐谱文件或文本")
    if not score.voices:
        raise ApiError("ERR_NO_VOICES", 422, "解析后没有音符")
    # MIDI performances are not on a notation grid; 1/16 quantisation makes
    # the measure table and jianpu durations meaningful.
    _normalize(score, quantize=0.25 if resolved == "midi" else None)
    return build_result(score, opts, source=src)


@router.post("/interchange")
def api_interchange(payload: dict):
    text = (payload.get("text") or "").strip()
    if not text:
        raise ApiError("ERR_FORMAT", 400, "请输入 tab/音名/简谱文本")
    fmt = payload.get("fmt") or "auto"
    opts = options_from_dict(payload.get("options") or {})
    score = parse_text(text, fmt)
    if not score.voices:
        raise ApiError("ERR_NO_VOICES", 422, "文本中没有解析到音符")
    _normalize(score)
    return build_result(score, opts, source=_source("text", fmt))


@router.post("/render")
def api_render(payload: dict):
    raw = payload.get("score")
    if not raw:
        raise ApiError("ERR_VALIDATION", 400, "缺少 score（v2 Score JSON）")
    score = score_from_dict(raw)
    opts = options_from_dict(payload.get("options") or {})
    if not score.voices:
        raise ApiError("ERR_NO_VOICES", 422, "Score 中没有声部")
    _normalize(score)
    return build_result(score, opts, source=score.source or _source("render"))


@router.post("/export")
def api_export(payload: dict):
    raw = payload.get("score")
    if not raw:
        raise ApiError("ERR_VALIDATION", 400, "缺少 score")
    score = score_from_dict(raw)
    opts = options_from_dict(payload.get("options") or {})
    _normalize(score)
    fmt = (payload.get("format") or "png").lower()
    conv = convert_score(copy_score(score), opts)
    tonic = jianpu_tonic_pc(conv.fifths_out, score.mode)
    render_score = Score(title=score.title, composer=score.composer,
                         fifths=conv.fifths_out, mode=score.mode,
                         meter=score.meter, tempo=score.tempo,
                         measures=score.measures,
                         voices=[Voice("melody", conv.melody)])
    if fmt in ("png", "pdf", "svg"):
        js = jianpu_from_melody(
            conv.melody, tonic, title=score.title, composer=score.composer,
            key_label=KEY_NAMES.get(score.fifths, "C"), mode=score.mode,
            meter=score.meter,
            tempo=score.tempo, measures=score.measures,
            pickup_beats=score.pickup_beats)
        doc = jianpu_layout(js)
        if fmt == "svg":
            return Response(jianpu_to_svg(doc), media_type="image/svg+xml",
                            headers={"Content-Disposition":
                                     'attachment; filename="harp-tab.svg"'})
        if fmt == "png":
            png = jianpu_to_png(doc)
            return Response(png, media_type="image/png",
                            headers={"Content-Disposition":
                                     'attachment; filename="harp-tab.png"'})
        return Response(jianpu_to_pdf(js), media_type="application/pdf",
                        headers={"Content-Disposition":
                                 'attachment; filename="harp-tab.pdf"'})
    if fmt == "midi":
        nn, dd = parse_meter(score.meter)
        blob = export_midi(conv.melody, fifths=conv.fifths_out,
                           meter=(nn, dd), tempo=score.tempo)
        return Response(blob, media_type="audio/midi",
                        headers={"Content-Disposition":
                                 'attachment; filename="harp-tab.mid"'})
    if fmt in ("text", "txt"):
        from backend.payload import build_result
        body = build_result(score, opts)["layers"]["tab_text"]
        return Response(body, media_type="text/plain; charset=utf-8",
                        headers={"Content-Disposition":
                                 'attachment; filename="harp-tab.txt"'})
    raise ApiError("ERR_EXPORT", 400, f"不支持的导出格式：{fmt}")


@router.post("/jobs/omr")
async def api_omr_job(
        file: UploadFile = File(...),
        notation: str = Form("auto"),
        page: int = Form(1),
        engine: str = Form("auto"),
        source_instrument: str = Form("auto"),
        capo: int = Form(0),
        octave_mode: str = Form("written"),
        options: str = Form(None)):
    data = await file.read()
    if not data:
        raise ApiError("ERR_FORMAT", 400, "图片为空")
    opts = json.loads(options) if options else {}
    try:
        from backend.omr_service import analyze as _analyze, OmrServiceError
    except Exception as exc:
        raise ApiError("ERR_OMR_DISABLED", 503,
                       "图片识别服务未安装", detail=str(exc), stage="omr")

    def run(job: Job):
        try:
            out = _analyze(
                data, file.filename or "", notation=notation, page=page,
                engine=engine, source_instrument=source_instrument,
                capo=capo, octave_mode=octave_mode, job=job)
        except OmrServiceError as exc:
            raise ApiError(exc.code, exc.status, exc.message,
                           detail=exc.detail, retryable=exc.retryable,
                           stage=exc.stage) from exc
        job.update(stage="render", progress=0.92, message="生成口琴谱…")
        score_dict = out.get("score") if isinstance(out, dict) else None
        if not score_dict:
            return {"partial": True, "message": "识别完成，但没有可展示结果",
                    "omr": out}
        score = _normalize(score_from_dict(score_dict))
        # OMR always reports a recognised key/meter (even if the user later
        # corrects them), so don't label them as "missing" in fidelity.
        score.key_explicit = True
        score.time_explicit = True
        conv_opts = options_from_dict(opts)
        if conv_opts.chosen_voice is None and out.get("chosen_voice") is not None:
            conv_opts.chosen_voice = int(out["chosen_voice"])
        result = build_result(score, conv_opts,
                              source=_source("omr", file.filename or "",
                                             url=out.get("source_url"),
                                             license=out.get("license")))
        result["omr"] = {
            "notation": out.get("notation"),
            "engine": out.get("engine"),
            "page": out.get("page"),
            "pages": out.get("pages"),
            "partial": out.get("partial"),
            "editable": True,
            "musicxml": out.get("musicxml", ""),
            "jianpu_text": out.get("jianpu_text", ""),
            "low_confidence": out.get("low_confidence", []),
            "warnings": out.get("warnings", []),
            "measure_report": {k: result["fidelity"].get(k)
                               for k in ("measures_checked", "measures_ok")},
        }
        return result

    job = JOBS.submit("omr", run)
    return JSONResponse(status_code=202, content=job.to_dict(include_result=False))


@router.post("/jobs/audio")
async def api_audio_job(
        file: UploadFile = File(...),
        mode: str = Form("mono"),
        bpm: str = Form(None),
        grid: str = Form("1/16"),
        options: str = Form(None)):
    data = await file.read()
    if not data:
        raise ApiError("ERR_AUDIO_FORMAT", 400, "音频为空")
    opts = json.loads(options) if options else {}
    try:
        from backend.audio_service import transcribe as _transcribe
    except Exception as exc:
        raise ApiError("ERR_AUDIO_DECODE", 503,
                       "音频转录组件未安装", detail=str(exc), stage="audio")

    def run(job: Job):
        job.update(stage="transcribe", progress=0.15, message="正在提取主旋律…")
        out = _transcribe(
            data, filename=file.filename or "", mode=mode,
            bpm=float(bpm) if bpm else None, grid=grid, options=opts,
            on_stage=lambda stage, progress, message: job.update(
                stage=stage, progress=progress, message=message),
            cancel_event=job.cancel_event)
        job.update(stage="render", progress=0.9, message="生成口琴谱…")
        if isinstance(out, Score):
            score = _normalize(out)
            return build_result(score, options_from_dict(opts),
                                source=_source("audio", file.filename or ""))
        if isinstance(out, dict):
            score = out.get("score")
            if isinstance(score, dict):
                out["score"] = score_to_dict(score_from_dict(score))
            return out
        return {"partial": True, "message": "转录完成，但没有可展示结果"}

    job = JOBS.submit("audio", run)
    return JSONResponse(status_code=202, content=job.to_dict(include_result=False))


@router.get("/jobs/{job_id}")
def api_job(job_id: str):
    job = JOBS.get(job_id)
    if job is None:
        raise ApiError("ERR_JOB_NOT_FOUND", 404, "任务不存在或已过期")
    return job.to_dict()


@router.post("/jobs/{job_id}/cancel")
def api_job_cancel(job_id: str):
    if not JOBS.cancel(job_id):
        raise ApiError("ERR_JOB_NOT_FOUND", 404, "任务不存在")
    return {"cancelled": True, "job_id": job_id}
