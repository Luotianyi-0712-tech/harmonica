"""OMR (optical music recognition) engine adapters + fallback registry.

Public surface:
- ``recognize(data, filename=..., hint=..., engine=...) -> RecognitionReport``
- ``available_engines()`` / ``engine_status()``
- ``OMRResult``, ``RecognitionReport``, error types
"""
from __future__ import annotations

from .base import (OMREngine, OMREngineUnavailable, OMRError, OMRRecognitionError,
                   OMRResult)
from .registry import (RecognitionReport, available_engines, engine_status,
                       recognize)

__all__ = [
    "OMREngine", "OMREngineUnavailable", "OMRError", "OMRRecognitionError",
    "OMRResult", "RecognitionReport", "available_engines", "engine_status",
    "recognize",
]
