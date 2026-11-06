"""A-tier conversion hook: library piece -> existing pipeline -> API payload.

This is the seam M4 can later point at ``backend.payload.build_result``: replace
:func:`build_payload` and the router keeps working. Until then it emits the
v1-compatible body the current frontend already understands, plus the v2
``input`` block required by contracts §7.2 (provider/license/url) and a stable
``result_id``.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict

from engine.numbertab import number_tokens
from engine.pipeline import Options, convert
from engine.tabmeta import readable_tab, tab_parts
from engine.tabtext import format_tab_block
from engine.transpose import tonic_pc

from ..errors import ApiError
from .models import PROVIDERS
from .search import get_midi

# M4's shared v2 payload builder. Imported defensively: if that module is being
# refactored, the library still serves the v1-compatible body below.
try:  # pragma: no cover - covered indirectly by the API tests
    from backend.payload import build_result as _build_v2
    from engine.keys import apply_detected_key as _apply_detected_key
    from engine.parsing import parse_input as _parse_input
    from engine.score import normalize as _normalize
    _HAS_V2 = True
except Exception:  # noqa: BLE001 - optional dependency on a sibling slice
    _HAS_V2 = False

_BACKENDS = ("chromatic", "diatonic", "tremolo")
_BEND_LEVELS = ("L1", "L2", "L3")
OPTION_KEYS = ("backend", "bend_level", "overblow", "harp_key_midi", "chosen_voice",
               "include_accompaniment", "transpose_semitones",
               "apply_key_adaptation", "suggest_adaptation")
# UI-facing aliases (the frontend sends harp_key/position on every request).
_UI_OPTION_KEYS = ("harp_key", "position")


def options_from_dict(raw: dict | None) -> Options:
    raw = raw or {}
    unknown = set(raw) - set(OPTION_KEYS) - set(_UI_OPTION_KEYS)
    if unknown:
        raise ApiError("ERR_VALIDATION", 400,
                       f"未知参数：{', '.join(sorted(unknown))}",
                       detail="allowed=" + ",".join(OPTION_KEYS + _UI_OPTION_KEYS),
                       stage="options")
    backend = raw.get("backend", "chromatic")
    if backend not in _BACKENDS:
        raise ApiError("ERR_VALIDATION", 400, f"未知后端：{backend}", stage="options")
    bend = raw.get("bend_level", "L2")
    if bend not in _BEND_LEVELS:
        raise ApiError("ERR_VALIDATION", 400, f"未知压音等级：{bend}", stage="options")
    kwargs = {k: raw[k] for k in OPTION_KEYS if k in raw}
    kwargs.setdefault("backend", "chromatic")
    kwargs.setdefault("bend_level", "L2")
    # Map UI aliases without changing the engine Options shape.
    harp_key = raw.get("harp_key")
    position = raw.get("position")
    if harp_key:
        kwargs["harp_key"] = str(harp_key)
        kwargs["position"] = int(position or 1)
        from engine.transpose import key_to_pc
        try:
            root = 60 + key_to_pc(str(harp_key))
        except Exception:
            root = None
        if root is not None and backend in ("diatonic", "tremolo"):
            kwargs["harp_key_midi"] = root
        if root is not None and backend == "diatonic" and int(position or 1) == 2:
            from engine.tables import KEY_NAMES, PC_TO_FIFTHS
            from engine.transpose import key_to_pc as _k2p
            try:
                kwargs["apply_key_adaptation"] = KEY_NAMES[
                    PC_TO_FIFTHS[(_k2p(str(harp_key)) + 7) % 12]]
            except Exception:
                pass
    try:
        return Options(**kwargs)
    except TypeError as exc:  # pragma: no cover - defensive
        raise ApiError("ERR_VALIDATION", 400, f"参数错误：{exc}", stage="options")


def _tonic_pc(result) -> int:
    return tonic_pc(result.fifths_out, result.score.mode)


def _result_id(piece: dict, file_sha1: str | None, opts: Options) -> str:
    raw = json.dumps({"id": piece["id"], "sha1": file_sha1,
                      "opts": {k: getattr(opts, k) for k in OPTION_KEYS}},
                     sort_keys=True, default=str)
    return "sha256:" + hashlib.sha256(raw.encode()).hexdigest()[:32]


def build_payload(result, piece: dict, *, opts: Options, file_sha1: str | None = None) -> dict:
    """Legacy body + v2 ``input`` + ``piece`` (see module docstring)."""
    melody = result.melody
    measures = [n.measure for n in melody]
    tabs = [readable_tab(t) for t in result.tabs]
    numbers = number_tokens(melody, _tonic_pc(result))
    tab_measures = measures if len(measures) == len(tabs) else None
    tab_text = format_tab_block(
        numbers=numbers, tabs=tabs, number_measures=measures,
        tab_measures=tab_measures, key_label=result.key_label,
        harp_note=result.harp_note, meta=result.score.meter, kind=result.backend)
    provider = piece.get("provider") or ""
    meta = PROVIDERS.get(provider)
    return {
        "schema": "harp-tab/v1+library",
        "result_id": _result_id(piece, file_sha1, opts),
        "input": {
            "kind": "midi",
            "name": f"{(piece.get('title') or piece['id'])[:80]}.mid",
            "url": piece.get("source_url") or (meta.homepage if meta else None),
            "license": piece.get("license"),
            "provider": provider,
            "piece_id": piece.get("id"),
        },
        "piece": piece,
        # --- v1 aliases: current SheetView / useSheetResult keep working ---
        "note_names": result.note_names,
        "tabs": result.tabs,
        "readable_tabs": tabs,
        "positions": [tab_parts(t) for t in result.tabs],
        "number_tokens": numbers,
        "tab_text": tab_text,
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
        "tonic_pc": _tonic_pc(result),
    }


def _source_of(piece: dict, meta) -> dict:
    return {
        "kind": "midi",
        "name": f"{(piece.get('title') or piece['id'])[:80]}.mid",
        "url": piece.get("source_url") or (meta.homepage if meta else None),
        "license": piece.get("license"),
        "provider": piece.get("provider"),
        "piece_id": piece.get("id"),
    }


def _v2_payload(data: bytes, piece: dict, opts: Options) -> dict:
    """Shared ``harp-tab/v2`` Result plus the library ``piece`` (contracts §7.2)."""
    score = _parse_input(data, "midi")
    score.title = piece.get("title") or ""
    score.composer = piece.get("composer") or ""
    _normalize(score, fill_rests_enabled=True, quantize=0.25)
    _apply_detected_key(score)
    meta = PROVIDERS.get(piece.get("provider") or "")
    out = _build_v2(score, opts, source=_source_of(piece, meta))
    out["piece"] = piece
    return out


def convert_piece(con, piece_id: str, options: dict | None = None) -> dict:
    data, row = get_midi(con, piece_id)
    if row is None:
        from .external import get_external
        if get_external(con, piece_id) is not None:
            raise ApiError(
                "ERR_LIBRARY_TIER", 403,
                "该曲目来自外站，本站不代理下载；请到原站下载后拖回来转换",
                detail=f"id={piece_id}", stage="library")
        raise ApiError("ERR_LIBRARY_NOT_FOUND", 404, "曲库中没有这首曲子",
                       detail=f"id={piece_id}", stage="library")
    piece = dict(row)
    if piece.get("tier") != "A":
        provider = piece.get("provider")
        raise ApiError(
            "ERR_LIBRARY_TIER", 403,
            "该曲目来自外站，本站不代理下载；请到原站下载后拖回来转换",
            detail=f"provider={provider}", stage="library")
    if data is None:
        raise ApiError("ERR_LIBRARY_NOT_FOUND", 404, "这首曲子还没有 MIDI 文件",
                       detail=f"id={piece_id}", stage="library")
    opts = options_from_dict(options)
    if _HAS_V2:
        return _v2_payload(data, piece, opts)
    result = convert(data, "midi", opts)
    return build_payload(result, piece, opts=opts, file_sha1=piece.get("midi_sha1"))
