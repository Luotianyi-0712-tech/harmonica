"""OMR engine registry and fallback orchestration.

The web layer asks the registry to recognise a score without caring which tool
succeeds. It can pin one engine by name, or let the registry walk a preference
chain and fall back when a tool is missing or fails. This is the seam that makes
"如果转不出来就退化" work: every attempted engine is recorded, and a final
failure raises a structured error the UI can explain.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .base import (OMREngine, OMREngineUnavailable, OMRError, OMRRecognitionError,
                   OMRResult)
from .audiveris import AudiverisEngine
from .homr import HomrEngine
from .oemer import OemerEngine

# default preference order: homr (photos) -> oemer -> audiveris (clean PDFs)
_DEFAULT_ORDER = ("homr", "oemer", "audiveris")


def _default_engines() -> dict[str, OMREngine]:
    return {
        "homr": HomrEngine(),
        "oemer": OemerEngine(),
        "audiveris": AudiverisEngine(),
    }


@dataclass
class RecognitionReport:
    """Result plus which engines were tried (for UI transparency)."""

    result: OMRResult | None = None
    attempted: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.result is not None and self.result.ok


class OMRRegistry:
    def __init__(self, engines: dict[str, OMREngine] | None = None,
                 order: tuple[str, ...] = _DEFAULT_ORDER):
        self._engines = engines if engines is not None else _default_engines()
        self._order = tuple(order)

    def names(self) -> list[str]:
        return list(self._engines)

    def get(self, name: str) -> OMREngine:
        eng = self._engines.get(name)
        if eng is None:
            raise OMREngineUnavailable(f"unknown OMR engine: {name}")
        return eng

    def available(self) -> list[str]:
        return [n for n in self._order
                if n in self._engines and self._engines[n].available()]

    def status(self) -> list[dict]:
        out = []
        for name in self._order:
            eng = self._engines.get(name)
            if eng is None:
                continue
            out.append({"name": name, "available": eng.available(),
                        "media": eng.media})
        return out

    def recognize(self, data: bytes, *, filename: str = "", hint: str = "",
                  engine: str | None = None) -> RecognitionReport:
        """Recognise with a pinned engine, or walk the fallback chain.

        Tries each candidate in order; on OMREngineUnavailable or
        OMRRecognitionError it records the reason and moves on. Returns a report
        whose ``result`` is None only when every candidate failed.
        """
        report = RecognitionReport()
        candidates = [engine] if engine else list(self._order)
        for name in candidates:
            eng = self._engines.get(name)
            if eng is None:
                report.errors.append(f"{name}: unknown engine")
                continue
            report.attempted.append(name)
            try:
                res = eng.recognize(data, filename=filename, hint=hint)
            except OMREngineUnavailable as exc:
                report.errors.append(f"{name}: unavailable ({exc})")
                continue
            except OMRRecognitionError as exc:
                report.errors.append(f"{name}: recognition failed ({exc})")
                continue
            except OMRError as exc:  # defensive catch-all
                report.errors.append(f"{name}: {exc}")
                continue
            if res.ok:
                report.result = res
                return report
            report.errors.append(f"{name}: empty result")
        return report


# module-level singleton used by the web layer
_registry = OMRRegistry()


def available_engines() -> list[str]:
    return _registry.available()


def engine_status() -> list[dict]:
    return _registry.status()


def recognize(data: bytes, *, filename: str = "", hint: str = "",
              engine: str | None = None) -> RecognitionReport:
    return _registry.recognize(data, filename=filename, hint=hint, engine=engine)
