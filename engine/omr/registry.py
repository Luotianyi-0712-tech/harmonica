"""OMR engine registry and fallback orchestration.

The web layer asks the registry to recognise a score without caring which tool
succeeds. It can pin one engine by name, or let the registry walk a preference
chain and fall back when a tool is missing or fails. This is the seam that makes
"如果转不出来就退化" work: every attempted engine is recorded, and a final
failure raises a structured error the UI can explain.

Chain policy (v2, measured on this box):

* ``homr`` is the only default staff engine — 99 % coverage, best median
  OMR-NED in the published benchmark, and the only one that survives photos.
* ``oemer`` is **broken** on onnxruntime 1.30 (ConvTranspose negative pads) and
  is never selected automatically.
* ``audiveris`` is strongest on clean printed PDFs but needs Java + AGPL and
  rejects low-resolution scans; it is opt-in only.

The jianpu engine is never part of this chain — it recognises a different
notation family and is selected explicitly by ``notation=jianpu``.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .audiveris import AudiverisEngine
from .base import (OMREngine, OMREngineUnavailable, OMRError, OMRRecognitionError,
                   OMRResult)
from .homr import HomrEngine
from .jianpu import JianpuEngine
from .oemer import OemerEngine

# order matters: first success wins
_DEFAULT_ORDER = ("homr",)
# never reached automatically even when installed
_EXPLICIT_ONLY = ("audiveris", "oemer")
# kept out of ``available`` altogether: the runtime cannot load their models
_BROKEN = {"oemer": "onnxruntime 1.30 无法加载 oemer 模型（ConvTranspose 负 pads）"}


def _default_engines() -> dict[str, OMREngine]:
    return {
        "homr": HomrEngine(),
        "oemer": OemerEngine(),
        "audiveris": AudiverisEngine(),
        "jianpu": JianpuEngine(),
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
            raise OMREngineUnavailable(f"未知的识别引擎：{name}")
        return eng

    def chain(self) -> list[str]:
        return list(self._order)

    def available(self) -> list[str]:
        names = list(self._order) + [n for n in self._engines if n not in self._order]
        return [n for n in names
                if n in self._engines and n not in _BROKEN
                and self._engines[n].available()]

    def status(self) -> list[dict]:
        out = []
        names = list(self._order) + [n for n in self._engines if n not in self._order]
        for name in names:
            eng = self._engines.get(name)
            if eng is None:
                continue
            item = eng.describe()
            item["explicit_only"] = name in _EXPLICIT_ONLY
            if name in _BROKEN:
                item["status"] = "broken"
                item["broken_reason"] = _BROKEN[name]
                item["available"] = False
            out.append(item)
        return out

    def recognize(self, data: bytes, *, filename: str = "", hint: str = "",
                  engine: str | None = None, page: int = 1,
                  cancel_event=None) -> RecognitionReport:
        """Recognise with a pinned engine, or walk the fallback chain.

        Tries each candidate in order; on ``OMREngineUnavailable`` or
        ``OMRRecognitionError`` it records the reason and moves on. Returns a
        report whose ``result`` is None only when every candidate failed.
        """
        report = RecognitionReport()
        if engine in ("", "auto", None):
            candidates = list(self._order)
        elif engine in _BROKEN:
            report.attempted.append(engine)
            report.errors.append(f"{engine}: {_BROKEN[engine]}")
            return report
        else:
            candidates = [engine]
        for name in candidates:
            eng = self._engines.get(name)
            if eng is None:
                report.errors.append(f"{name}: 未知引擎")
                continue
            report.attempted.append(name)
            try:
                res = eng.recognize(data, filename=filename, hint=hint,
                                    page=page, cancel_event=cancel_event)
            except OMREngineUnavailable as exc:
                report.errors.append(f"{name}: 未安装（{exc}）")
                continue
            except OMRRecognitionError as exc:
                report.errors.append(f"{name}: 识别失败（{exc}）")
                continue
            except OMRError as exc:  # defensive catch-all
                report.errors.append(f"{name}: {exc}")
                continue
            if res.ok:
                report.result = res
                return report
            report.errors.append(f"{name}: 空结果")
        return report


# module-level singleton used by the web layer
_registry = OMRRegistry()


def default_registry() -> OMRRegistry:
    return _registry


def available_engines() -> list[str]:
    return _registry.available()


def engine_status() -> list[dict]:
    return _registry.status()


def recognize(data: bytes, *, filename: str = "", hint: str = "",
              engine: str | None = None, page: int = 1,
              cancel_event=None) -> RecognitionReport:
    return _registry.recognize(data, filename=filename, hint=hint,
                               engine=engine, page=page,
                               cancel_event=cancel_event)
