"""Seam: OMR registry + fallback orchestration (fake engines)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine.omr.base import (OMREngine, OMREngineUnavailable,  # noqa: E402
                             OMRRecognitionError, OMRResult)
from engine.omr.registry import OMRRegistry  # noqa: E402

GOOD_XML = b'<?xml version="1.0"?><score-partwise version="3.1"></score-partwise>'


class FakeEngine(OMREngine):
    def __init__(self, name, *, present=True, ok=True, empty=False):
        self.name = name
        self.present = present
        self.ok = ok
        self.empty = empty
        self.calls = 0

    def available(self):
        return self.present

    def recognize(self, data, *, filename="", hint="", page=1, cancel_event=None):
        self.calls += 1
        if not self.present:
            raise OMREngineUnavailable(f"{self.name} missing")
        if not self.ok:
            raise OMRRecognitionError(f"{self.name} broke")
        if self.empty:
            return OMRResult(musicxml=b"", engine=self.name)
        return OMRResult(musicxml=GOOD_XML, engine=self.name, source=filename)


def test_available_lists_only_present():
    reg = OMRRegistry({"a": FakeEngine("a", present=True),
                       "b": FakeEngine("b", present=False)}, order=("a", "b"))
    assert reg.available() == ["a"]


def test_pinned_engine_used():
    a, b = FakeEngine("a"), FakeEngine("b")
    reg = OMRRegistry({"a": a, "b": b}, order=("a", "b"))
    rep = reg.recognize(b"x", engine="b")
    assert rep.ok and rep.result.engine == "b"
    assert a.calls == 0 and b.calls == 1


def test_fallback_skips_unavailable():
    a = FakeEngine("a", present=False)
    b = FakeEngine("b")
    reg = OMRRegistry({"a": a, "b": b}, order=("a", "b"))
    rep = reg.recognize(b"x")
    assert rep.ok and rep.result.engine == "b"
    assert rep.attempted == ["a", "b"]
    assert any(("未安装" in e) or ("unavailable" in e) or ("disabled" in e) for e in rep.errors)


def test_fallback_skips_failed_engine():
    a = FakeEngine("a", ok=False)
    b = FakeEngine("b")
    reg = OMRRegistry({"a": a, "b": b}, order=("a", "b"))
    rep = reg.recognize(b"x")
    assert rep.ok and rep.result.engine == "b"


def test_all_fail_returns_no_result():
    a = FakeEngine("a", ok=False)
    b = FakeEngine("b", present=False)
    reg = OMRRegistry({"a": a, "b": b}, order=("a", "b"))
    rep = reg.recognize(b"x")
    assert not rep.ok
    assert rep.result is None
    assert len(rep.errors) == 2


def test_empty_result_treated_as_failure():
    a = FakeEngine("a", empty=True)
    b = FakeEngine("b")
    reg = OMRRegistry({"a": a, "b": b}, order=("a", "b"))
    rep = reg.recognize(b"x")
    assert rep.ok and rep.result.engine == "b"


def test_status_reports_media():
    reg = OMRRegistry({"homr": FakeEngine("homr")}, order=("homr",))
    st = reg.status()
    assert st[0]["name"] == "homr" and "media" in st[0]
