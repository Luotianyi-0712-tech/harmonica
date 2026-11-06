"""OMR (optical music recognition) engine adapters + fallback registry.

Public surface:

- ``recognize(data, filename=..., engine=..., page=..., cancel_event=...)``
- ``available_engines()`` / ``engine_status()``
- ``prepare()`` / ``classify_notation()`` — image preprocessing and notation-family
  detection (staff / jianpu / tab), used by the upload page before recognition
- ``OMRResult``, ``RecognitionReport``, error types
"""
from __future__ import annotations

from .base import (OMREngine, OMREngineUnavailable, OMRError, OMRRecognitionError,
                   OMRResult, OMRTimeoutError)
from .classify import NotationInfo, classify as classify_notation
from .preprocess import PreparedImage, prepare
from .registry import (RecognitionReport, available_engines, default_registry,
                       engine_status, recognize)

__all__ = [
    "OMREngine", "OMREngineUnavailable", "OMRError", "OMRRecognitionError",
    "OMRResult", "OMRTimeoutError", "RecognitionReport",
    "available_engines", "default_registry", "engine_status", "recognize",
    "NotationInfo", "classify_notation", "PreparedImage", "prepare",
]
