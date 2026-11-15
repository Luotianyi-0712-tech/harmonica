"""OMR orchestration service (sync, thread-pool friendly).

``backend/jobs.py`` runs heavy work on a worker thread and this module is the
function that thread calls. It is deliberately **not** an API router: route
shapes belong to ``backend/routers/omr.py`` (M4) and ``backend/main.py`` stays a
pure assembly point.

Pipeline (one page per call)::

    preprocess -> classify -> recognize -> normalize -> melody

The result is a JSON-friendly dict shaped for the UI, not the full ``Result v2``
contract (M4 wraps it). It always contains an editable text or MusicXML so the
user can correct instead of staring at a blank error card.

Correction loop: :func:`rerender` re-parses edited text/MusicXML and re-derives
the score *without* touching OCR — that is what makes "改完只重渲染" true.
"""
from __future__ import annotations

import hashlib
import threading
from collections import OrderedDict
from dataclasses import asdict
from typing import Any

from engine.jianputext import parse_number_text
from engine.melody import extract_melody, pick_melody_voice
from engine.model import EngineError, Score
from engine.omr.classify import classify as classify_notation
from engine.omr.preprocess import prepare as preprocess_image
from engine.omr.voice_select import (merge_selected_staff,
                                     select_melody_voice)
from engine.omr import recognize as omr_recognize
from engine.omr.base import (OMREngineUnavailable, OMRRecognitionError,
                             OMRTimeoutError)
from engine.parsing import parse_input
from engine.score import beats_per_measure, normalize, parse_meter

_EPS = 1e-6
_CACHE_SIZE = 8
_cache: "OrderedDict[str, dict]" = OrderedDict()
_cache_lock = threading.Lock()


class OmrServiceError(Exception):
    """Service-level failure carrying the shared error contract (§8)."""

    def __init__(self, code: str, message: str, *, detail: str = "",
                 status: int = 422, retryable: bool = False, stage: str = ""):
        super().__init__(message)
        self.code = code
        self.message = message
        self.detail = detail
        self.status = status
        self.retryable = retryable
        self.stage = stage

    def to_dict(self) -> dict:
        return {"code": self.code, "message": self.message, "detail": self.detail,
                "retryable": self.retryable, "stage": self.stage}


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def _cache_key(data: bytes, options: dict) -> str:
    digest = hashlib.sha256(data).hexdigest()
    tail = "|".join(f"{k}={options[k]}" for k in sorted(options))
    return f"{digest}|{tail}"


def _cache_get(key: str) -> dict | None:
    with _cache_lock:
        item = _cache.get(key)
        if item is None:
            return None
        _cache.move_to_end(key)
        return item


def _cache_put(key: str, value: dict) -> None:
    with _cache_lock:
        _cache[key] = value
        _cache.move_to_end(key)
        while len(_cache) > _CACHE_SIZE:
            _cache.popitem(last=False)


def clear_cache() -> None:
    with _cache_lock:
        _cache.clear()


def _note_dict(note) -> dict:
    return {"midi": note.midi, "start": round(note.start, 6),
            "duration": round(note.duration, 6), "measure": note.measure,
            "id": note.id, "tie": bool(note.tie_to_next),
            "confidence": note.confidence}


def _apply_guitar(score: Score, *, octave_mode: str, capo: int) -> list[str]:
    """Guitar notation fixes: written pitch is one octave above sounding."""
    warnings: list[str] = []
    shift = 0
    if octave_mode == "sounding":
        shift -= 12
        warnings.append("吉他谱：记谱比实音高八度，已降 12 个半音到实际音高")
    if capo:
        shift += int(capo)
        warnings.append(f"变调夹 capo={capo}：实际发声音高 +{capo} 个半音")
    if shift:
        for voice in score.voices:
            for note in voice.notes:
                if not note.is_rest:
                    note.midi += shift
    return warnings


def _measure_report(score: Score, melody: list | None = None) -> dict:
    """How many bars add up, measured on the **folded melody**.

    Two wrong baselines used to live here: summing every voice double-counts
    chords (a 4-voice hymn bar reads 8-16 beats and scores 0/29), and summing
    the un-folded melody counts the same onset several times. The folded melody
    gives the number the payload reports (16/29 on the reference page).

    ``measures_ok``        sum of melody durations starting in the bar
    ``measures_covered_ok`` melody actually *covering* the bar (a note that
                           starts a beat late leaves a hole) — stricter, and a
                           better signal of a note that drifted across a
                           barline.
    """
    if not score.measures:
        return {"measures_checked": 0, "measures_ok": 0,
                "measures_covered_ok": 0}
    from engine.melody import melody_rests

    bar = beats_per_measure(score.meter)
    if melody is None:
        if not score.voices:
            return {"measures_checked": len(score.measures), "measures_ok": 0,
                    "measures_covered_ok": 0}
        voice_index = max(range(len(score.voices)),
                          key=lambda i: len(score.voices[i].notes))
        melody = extract_melody(score, voice_index)[0]

    by_number = {m.number: m for m in score.measures}
    totals: dict[int, float] = {}
    covered: dict[int, float] = {}
    for note in melody:
        if note.is_rest:
            continue
        totals[note.measure] = totals.get(note.measure, 0.0) + note.duration
        measure = by_number.get(note.measure)
        if measure is None:
            continue
        start = max(note.start, measure.start)
        stop = min(note.start + note.duration, measure.end)
        if stop > start:
            covered[measure.number] = covered.get(measure.number, 0.0) + (stop - start)
    rests = melody_rests(score, melody)
    for rest in rests:
        totals[rest.measure] = totals.get(rest.measure, 0.0) + rest.duration
        covered[rest.measure] = covered.get(rest.measure, 0.0) + rest.duration

    ok = covered_ok = 0
    for measure in score.measures:
        expected = measure.beats if measure.pickup else bar
        if abs(totals.get(measure.number, 0.0) - expected) <= 0.25:
            ok += 1
        if abs(covered.get(measure.number, 0.0) - expected) <= 0.25:
            covered_ok += 1
    return {"measures_checked": len(score.measures), "measures_ok": ok,
            "measures_covered_ok": covered_ok}


def _score_payload(score: Score, *, engine: str, notation: str, page: int,
                   pages: int, warnings: list[str], partial: bool,
                   low_confidence: list[dict] | None = None,
                   musicxml: str = "", text: str = "",
                   chosen_voice: int | None = None) -> dict:
    # OMR voices are split by (part, staff) and named structurally
    # (``Piano.5.s2`` / ``Voice.1``): "most notes" usually picks the piano left
    # hand. The selector groups by staff, drops tiny fragments and takes the
    # highest-register group; an explicit chosen_voice always wins. On the
    # automatic path, fold sibling voices of that staff into the representative
    # so the top-staff skyline is complete. See engine/omr/voice_select.py and
    # research/harp-omr-voice-guitar-2026-11-15.md.
    auto_selected = not (chosen_voice is not None
                         and 0 <= chosen_voice < len(score.voices))
    voice_index = select_melody_voice(score, chosen_voice)
    if auto_selected:
        merge_selected_staff(score, voice_index)
    normalize(score)
    melody, decompositions = extract_melody(score, voice_index)

    payload: dict[str, Any] = {
        "schema": "harp-omr/v1",
        "notation": notation,
        "engine": engine,
        "page": page,
        "pages": pages,
        "partial": bool(partial),
        "editable": True,
        "musicxml": musicxml,
        "jianpu_text": text,
        "score": {
            "title": score.title, "composer": score.composer,
            "fifths": score.fifths, "mode": score.mode, "meter": score.meter,
            "tempo": score.tempo, "pickup_beats": score.pickup_beats,
            "measures": [asdict(m) for m in score.measures],
            "voices": [{"name": v.name,
                        "notes": [asdict(n) for n in v.notes]}
                       for v in score.voices],
            "warnings": list(score.warnings),
        },
        "chosen_voice": voice_index,
        "voice_count": len(score.voices),
        "melody": [_note_dict(n) for n in melody],
        "decompositions": [{"action": d.action, "measure": d.measure,
                            "detail": d.detail} for d in decompositions],
        "low_confidence": list(low_confidence or []),
        "warnings": warnings + list(score.warnings),
        "fidelity": {"rhythm_exact": notation == "staff" or not partial,
                     "lost": [], **_measure_report(score, melody)},
    }
    if notation == "jianpu":
        payload["fidelity"]["lost"].append("图片识别：音高/时值以人工校正为准")
    return payload


# ---------------------------------------------------------------------------
# public: analyse
# ---------------------------------------------------------------------------


def analyze(data: bytes, filename: str = "", *, notation: str = "auto",
            page: int = 1, engine: str = "auto",
            source_instrument: str = "auto", capo: int = 0,
            octave_mode: str = "written", chosen_voice: int | None = None,
            job=None, cancel_event=None, use_cache: bool = True) -> dict:
    """Image/PDF bytes -> editable OMR result.

    ``job`` is the optional ``backend.jobs.Job`` whose ``update()`` receives
    stage/progress, and whose ``cancel_event`` stops the subprocess.
    """
    options = {"notation": notation, "page": page, "engine": engine,
               "instrument": source_instrument, "capo": capo,
               "octave": octave_mode}
    key = _cache_key(data, options)
    if use_cache:
        cached = _cache_get(key)
        if cached is not None:
            return cached

    cancel = cancel_event if cancel_event is not None else getattr(job, "cancel_event", None)

    def report(stage: str, progress: float, message: str) -> None:
        if job is not None and hasattr(job, "update"):
            job.update(stage=stage, progress=progress, message=message)

    if not data:
        raise OmrServiceError("ERR_MEDIA", "空文件", detail="0 bytes",
                              status=415, stage="preprocess")

    report("preprocess", 0.05, "正在预处理图片/PDF")
    try:
        prepared = preprocess_image(data, filename, page=page)
    except ValueError as exc:
        raise OmrServiceError("ERR_MEDIA", "无法读取这个文件",
                              detail=str(exc), status=415,
                              stage="preprocess") from exc
    if cancel is not None and getattr(cancel, "is_set", lambda: False)():
        raise OmrServiceError("ERR_OMR", "已取消", status=499, stage="preprocess")

    report("classify", 0.2, "正在判断记谱类型")
    info = classify_notation(prepared.to_array())
    requested = (notation or "auto").lower()
    family = info.notation
    # ``site`` is the image-page online-score mode: the origin page is a 简谱
    # site, but catalogues sometimes serve a staff-notation page (e.g. 青花瓷).
    # Prefer jianpu for unknown/dense numbered pages, but let a confident staff
    # detection route to homr instead of forcing the wrong OCR engine.
    if requested == "site":
        if family == "staff":
            requested = "staff"
        elif family == "tab":
            requested = "site"          # falls through to the tab rejection
        else:
            requested = "jianpu"
            family = "jianpu"
    if requested in ("staff", "jianpu") and family == "unknown":
        # an explicit choice beats a low-confidence guess
        family = requested
    if requested in ("staff", "jianpu") and family != requested:
        # never silently obey the wrong choice, but do obey the user
        family = requested

    if family == "tab":
        raise OmrServiceError(
            "ERR_OMR",
            "暂不支持六线谱自动识别",
            detail=("检测到 4/6 线谱（tab）。请上传五线谱/简谱，"
                    "或把 tab 文本粘贴到「口琴谱互转」页"),
            status=422, stage="classify")
    if family == "unknown":
        if "文字" in info.reason or "封面" in info.reason:
            message = "这张图看起来是文字或封面，不是乐谱；请上传谱面所在的那一页"
        elif info.glyphs == 0:
            message = "没找到乐谱：这张图里既没有五线谱也没有数字谱"
        else:
            message = "没找到可识别的乐谱，请裁掉无关内容后重试"
        raise OmrServiceError("ERR_OMR", message,
                              detail=info.reason, status=422, stage="classify")

    low_confidence: list[dict] = []
    warnings: list[str] = list(prepared.warnings)
    if info.confidence < 0.6:
        low_confidence.append({"stage": "classify",
                               "reasons": ["low_notation_confidence"],
                               "confidence": round(info.confidence, 3)})

    report("recognize", 0.35,
           "正在识别五线谱" if family == "staff" else "正在识别数字简谱")
    engine_name = (engine or "auto").lower()
    if family == "jianpu":
        pinned = None if engine_name in ("", "auto", "jianpu") else engine_name
        if pinned and pinned != "jianpu":
            warnings.append(f"简谱只能用 jianpu 引擎，已忽略 engine={pinned}")
        pinned = "jianpu"
    else:
        pinned = None if engine_name in ("", "auto") else engine_name

    report_obj = omr_recognize(data, filename=filename, engine=pinned, page=page,
                               cancel_event=cancel)
    if not report_obj.ok:
        detail = "; ".join(report_obj.errors) or "all engines failed"
        code, status = "ERR_OMR", 422
        if any("未安装" in e for e in report_obj.errors):
            code, status = "ERR_OMR_DISABLED", 503
        raise OmrServiceError(code, _friendly_failure(family), detail=detail,
                              status=status, stage="recognize")

    result = report_obj.result
    warnings.extend(result.warnings)
    low_confidence.extend(result.low_confidence)

    report("normalize", 0.8, "正在整理乐谱结构")
    if result.notation == "jianpu" or result.text:
        text = result.text
        try:
            score = parse_number_text(text)
        except EngineError as exc:
            # keep the text: nothing is more useless than an error card when
            # the user could simply fix one token
            warnings.append(f"简谱文本无法解析，已保留可编辑文本：{exc}")
            payload = _empty_payload(engine=result.engine, notation="jianpu",
                                     page=result.page, pages=result.pages,
                                     warnings=warnings, partial=True,
                                     low_confidence=low_confidence, text=text)
            payload["classification"] = info.to_dict()
            payload["attempted"] = report_obj.attempted
            payload["omr_errors"] = report_obj.errors
            payload["warnings"] = warnings
            return payload
        if source_instrument == "guitar":
            warnings.extend(_apply_guitar(score, octave_mode=octave_mode, capo=capo))
        report("render", 0.95, "正在生成可编辑结果")
        payload = _score_payload(
            score, engine=result.engine, notation="jianpu",
            page=result.page, pages=result.pages, warnings=warnings,
            partial=result.partial, low_confidence=low_confidence,
            text=text, chosen_voice=chosen_voice)
    else:
        xml_text = result.musicxml.decode("utf-8", "replace")
        try:
            score = parse_input(result.musicxml, "musicxml")
        except EngineError as exc:
            warnings.append(f"MusicXML 无法解析，已保留原文件：{exc}")
            payload = _empty_payload(engine=result.engine, notation="staff",
                                     page=result.page, pages=result.pages,
                                     warnings=warnings, partial=True,
                                     low_confidence=low_confidence,
                                     musicxml=xml_text)
            payload["classification"] = info.to_dict()
            payload["attempted"] = report_obj.attempted
            payload["omr_errors"] = report_obj.errors
            payload["warnings"] = warnings
            return payload
        if source_instrument == "guitar":
            warnings.extend(_apply_guitar(score, octave_mode=octave_mode, capo=capo))
        report("render", 0.95, "正在生成可编辑结果")
        payload = _score_payload(
            score, engine=result.engine, notation="staff",
            page=result.page, pages=result.pages, warnings=warnings,
            partial=result.partial, low_confidence=low_confidence,
            musicxml=result.musicxml.decode("utf-8", "replace"),
            chosen_voice=chosen_voice)

    payload["classification"] = info.to_dict()
    payload["attempted"] = report_obj.attempted
    payload["omr_errors"] = report_obj.errors
    if payload["notation"] == "staff":
        ok = payload["fidelity"]["measures_ok"]
        checked = payload["fidelity"]["measures_checked"]
        if checked and ok / checked < 0.8:
            warnings.append(
                f"识别结果只有 {ok}/{checked} 小节拍数正确，建议人工校正")
    payload["warnings"] = warnings

    if use_cache and not payload["partial"]:
        _cache_put(key, payload)
    return payload


def _empty_payload(*, engine: str, notation: str, page: int, pages: int,
                   warnings: list[str], partial: bool,
                   low_confidence: list[dict] | None = None,
                   musicxml: str = "", text: str = "") -> dict:
    """A payload with no parsed score but with the editable source kept."""
    return {
        "schema": "harp-omr/v1",
        "notation": notation,
        "engine": engine,
        "page": page,
        "pages": pages,
        "partial": True,
        "editable": True,
        "musicxml": musicxml,
        "jianpu_text": text,
        "score": None,
        "chosen_voice": 0,
        "voice_count": 0,
        "melody": [],
        "decompositions": [],
        "low_confidence": list(low_confidence or []),
        "warnings": list(warnings),
        "fidelity": {"rhythm_exact": False, "lost": [],
                     "measures_checked": 0, "measures_ok": 0},
    }


def _friendly_failure(family: str) -> str:
    if family == "jianpu":
        return "没能从这张图里认出数字简谱，请裁到单行、放大后重试"
    return "没能从这张图里认出五线谱，请裁到单个谱表、提高分辨率后重试"


# ---------------------------------------------------------------------------
# public: correction loop (no OCR)
# ---------------------------------------------------------------------------


def rerender(*, jianpu_text: str | None = None, musicxml: str | bytes | None = None,
             engine: str = "manual", notation: str | None = None,
             source_instrument: str = "auto", capo: int = 0,
             octave_mode: str = "written", chosen_voice: int | None = None,
             page: int = 1, pages: int = 1,
             low_confidence: list[dict] | None = None,
             warnings: list[str] | None = None) -> dict:
    """Re-parse edited text/MusicXML and rebuild the payload. No OCR involved."""
    warnings = list(warnings or [])
    if jianpu_text:
        try:
            score = parse_number_text(jianpu_text)
        except EngineError as exc:
            raise OmrServiceError("ERR_VALIDATION", "简谱文本有语法错误",
                                  detail=str(exc), status=400,
                                  stage="normalize") from exc
        family = "jianpu"
        text = jianpu_text
        xml = ""
    elif musicxml:
        raw = musicxml.encode("utf-8") if isinstance(musicxml, str) else musicxml
        try:
            score = parse_input(raw, "musicxml")
        except EngineError as exc:
            raise OmrServiceError("ERR_VALIDATION", "MusicXML 无法解析",
                                  detail=str(exc), status=400,
                                  stage="normalize") from exc
        family = "staff"
        text = ""
        xml = raw.decode("utf-8", "replace")
    else:
        raise OmrServiceError("ERR_VALIDATION", "需要简谱文本或 MusicXML",
                              detail="jianpu_text 与 musicxml 至少给一个",
                              status=400, stage="normalize")

    if source_instrument == "guitar":
        warnings.extend(_apply_guitar(score, octave_mode=octave_mode, capo=capo))
    payload = _score_payload(
        score, engine=engine, notation=notation or family, page=page,
        pages=pages, warnings=warnings, partial=False,
        low_confidence=low_confidence, musicxml=xml, text=text,
        chosen_voice=chosen_voice)
    payload["warnings"] = warnings
    return payload


def apply_patch(payload: dict, patches: list[dict]) -> dict:
    """Apply per-note edits (``{index, midi?, duration?, is_rest?}``).

    ``index`` refers to ``payload["melody"]``. Returns a fresh payload produced
    through :func:`rerender` so every downstream layer stays consistent.
    """
    score = _score_from_payload(payload)
    try:
        melody = extract_melody(score, payload.get("chosen_voice", 0))[0]
    except EngineError as exc:
        raise OmrServiceError("ERR_VALIDATION", "没有可修改的音符",
                              detail=str(exc), status=400,
                              stage="normalize") from exc
    by_id = {n.id: n for n in melody}
    for patch in patches:
        index = int(patch.get("index", -1))
        if not 0 <= index < len(melody):
            raise OmrServiceError("ERR_VALIDATION", f"音符号 {index} 超出范围",
                                  detail=f"melody has {len(melody)} notes",
                                  status=400, stage="normalize")
        note = melody[index]
        target = by_id.get(note.id, note)
        if "midi" in patch and patch["midi"] is not None:
            midi = int(patch["midi"])
            if not 0 <= midi <= 127:
                raise OmrServiceError("ERR_VALIDATION", f"MIDI 音高越界：{midi}",
                                      status=400, stage="normalize")
            target.midi = midi
        if "duration" in patch and patch["duration"] is not None:
            duration = float(patch["duration"])
            if duration <= 0:
                raise OmrServiceError("ERR_VALIDATION", "时值必须大于 0",
                                      status=400, stage="normalize")
            target.duration = duration
    return _score_payload(
        score, engine=payload.get("engine", "manual"),
        notation=payload.get("notation", "staff"),
        page=payload.get("page", 1), pages=payload.get("pages", 1),
        warnings=list(payload.get("warnings") or []),
        partial=False, low_confidence=list(payload.get("low_confidence") or []),
        musicxml=payload.get("musicxml", ""),
        text=payload.get("jianpu_text", ""),
        chosen_voice=payload.get("chosen_voice"))


def _score_from_payload(payload: dict) -> Score:
    """Rebuild a Score from the JSON payload (stable note ids preserved)."""
    from engine.model import Measure, Note, Voice

    raw = payload.get("score") or {}
    score = Score(title=raw.get("title", ""), composer=raw.get("composer", ""),
                  fifths=int(raw.get("fifths", 0)), mode=raw.get("mode", "major"),
                  meter=raw.get("meter", "4/4"), tempo=int(raw.get("tempo", 90)),
                  pickup_beats=float(raw.get("pickup_beats", 0.0) or 0.0))
    for v in raw.get("voices", []):
        notes = [Note(**{k: n[k] for k in n if k in Note.__dataclass_fields__})
                 for n in v.get("notes", [])]
        score.voices.append(Voice(v.get("name", ""), notes))
    for m in raw.get("measures", []):
        score.measures.append(Measure(**{k: m[k] for k in m
                                         if k in Measure.__dataclass_fields__}))
    return score


def meter_beats(meter: str) -> float:
    """Small helper for callers/tests (``4/4`` -> 4.0)."""
    num, den = parse_meter(meter)
    return num * 4.0 / den
