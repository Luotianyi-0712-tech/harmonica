"""Staff-notation adapters: homr (default), audiveris (opt-in), registry policy.

Most tests use a **fake** recogniser binary so they stay fast and hermetic; the
one that runs the real 1.2 GB homr model is gated behind ``OMR_SLOW=1``.

    OMR_SLOW=1 pytest -q tests/test_omr_homr.py
"""
from __future__ import annotations

import os
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine.omr import engine_status                        # noqa: E402
from engine.omr.audiveris import AudiverisEngine            # noqa: E402
from engine.omr.base import (OMREngineUnavailable,          # noqa: E402
                             OMRTimeoutError)
from engine.omr.homr import HomrEngine                      # noqa: E402
from engine.omr.registry import OMRRegistry                 # noqa: E402
from tests.helpers import musicxml                          # noqa: E402

SAMPLES = ROOT / "tests" / "fixtures" / "repo-samples"
SCORE = musicxml([[(60, 0.0, 1.0), (62, 1.0, 1.0), (64, 2.0, 2.0)]])


def _write_script(tmp_path: Path, name: str, body: str) -> str:
    path = tmp_path / name
    path.write_text(body, encoding="utf-8")
    return f"{sys.executable} {path}"


def _insert_value() -> str:
    # the MusicXML as a python bytes literal the fake binary can write out
    return repr(SCORE)


# ---------------------------------------------------------------------------
# registry policy
# ---------------------------------------------------------------------------


def test_default_chain_is_homr_only():
    assert OMRRegistry().chain() == ["homr"]


def test_oemer_is_marked_broken_and_never_available():
    status = {item["name"]: item for item in engine_status()}
    assert status["oemer"]["status"] == "broken"
    assert status["oemer"]["available"] is False
    assert "onnxruntime" in status["oemer"]["broken_reason"]
    assert status["homr"]["status"] == "ok"
    assert status["audiveris"]["explicit_only"] is True


def test_oemer_pinned_request_fails_fast_without_running():
    report = OMRRegistry().recognize(b"whatever", engine="oemer")
    assert not report.ok
    assert report.attempted == ["oemer"]
    assert any("onnxruntime" in e for e in report.errors)


# ---------------------------------------------------------------------------
# homr adapter
# ---------------------------------------------------------------------------


def test_homr_missing_binary_is_unavailable():
    engine = HomrEngine(command="/nonexistent/homr-binary")
    assert engine.available() is False
    with pytest.raises(OMREngineUnavailable):
        engine.recognize(b"\x89PNG", filename="x.png")


def test_homr_renders_pdf_before_invoking_the_tool(tmp_path):
    """homr only reads rasters: a PDF must reach it as a PNG, and page 2 must
    be the one rendered."""
    record = tmp_path / "argv.txt"
    script = _write_script(tmp_path, "fake_homr.py", f"""
import sys, pathlib
args = sys.argv[1:]
pathlib.Path({str(record)!r}).write_text(" ".join(args))
src = pathlib.Path(args[0])
assert src.suffix == ".png", src
src.with_suffix(".musicxml").write_bytes({_insert_value()})
""")
    pdf = SAMPLES / "cwmrhondda.pdf"
    if not pdf.exists():
        pytest.skip("PDF sample missing")
    engine = HomrEngine(command=script, timeout=60)
    result = engine.recognize(pdf.read_bytes(), filename="cwmrhondda.pdf", page=2)
    assert result.ok
    assert result.page == 2 and result.pages == 2
    invoked = record.read_text()
    assert ".png" in invoked and ".pdf" not in invoked
    assert any("300dpi" in w for w in result.warnings)


def test_homr_timeout_keeps_partial_musicxml(tmp_path):
    script = _write_script(tmp_path, "slow_homr.py", f"""
import sys, pathlib, time
src = pathlib.Path(sys.argv[1])
src.with_suffix(".musicxml").write_bytes({_insert_value()})
time.sleep(30)
""")
    engine = HomrEngine(command=script, timeout=2)
    result = engine.recognize(SCORE[:0] + (SAMPLES / "twinkle.jianpu.png").read_bytes(),
                              filename="twinkle.jianpu.png")
    assert result.ok
    assert result.partial is True
    assert any("超时" in w for w in result.warnings)


def test_homr_timeout_without_output_raises(tmp_path):
    script = _write_script(tmp_path, "sleepy.py", "import time\ntime.sleep(30)\n")
    engine = HomrEngine(command=script, timeout=2)
    with pytest.raises(OMRTimeoutError):
        engine.recognize((SAMPLES / "twinkle.jianpu.png").read_bytes(),
                         filename="twinkle.jianpu.png")


def test_homr_reports_a_useful_error_when_it_produces_nothing(tmp_path):
    script = _write_script(tmp_path, "mute.py",
                           "import sys\nprint('The file format is not "
                           "supported, please provide a JPG or PNG image file')\n")
    engine = HomrEngine(command=script, timeout=30)
    with pytest.raises(Exception) as excinfo:  # noqa: PT011 - message is the point
        engine.recognize((SAMPLES / "twinkle.jianpu.png").read_bytes(),
                         filename="x.png")
    assert "JPG" in str(excinfo.value) or "MusicXML" in str(excinfo.value)


# ---------------------------------------------------------------------------
# audiveris adapter (opt-in, not installed here)
# ---------------------------------------------------------------------------


def test_audiveris_uses_transcribe_and_reads_mxl(tmp_path):
    record = tmp_path / "argv.txt"
    script = _write_script(tmp_path, "fake_audiveris.py", f"""
import sys, pathlib, zipfile
args = sys.argv[1:]
pathlib.Path({str(record)!r}).write_text(" ".join(args))
out = pathlib.Path(args[args.index("-output") + 1])
out.mkdir(parents=True, exist_ok=True)
with zipfile.ZipFile(out / "book.mxl", "w") as zf:
    zf.writestr("score.xml", {SCORE.decode("utf-8")!r})
""")
    engine = AudiverisEngine(command=script, timeout=60)
    assert engine.available()
    result = engine.recognize((SAMPLES / "twinkle.jianpu.png").read_bytes(),
                              filename="twinkle.jianpu.png")
    assert result.ok
    assert result.musicxml.startswith(b"<?xml")
    invoked = record.read_text()
    assert "-transcribe" in invoked
    assert "-export" in invoked
    assert "-sheets" in invoked


def test_audiveris_not_installed_is_503_material():
    engine = AudiverisEngine(command="/nonexistent/audiveris")
    assert engine.available() is False
    with pytest.raises(OMREngineUnavailable):
        engine.recognize(b"x", filename="x.png")


# ---------------------------------------------------------------------------
# real model (slow)
# ---------------------------------------------------------------------------


@pytest.mark.slow
@pytest.mark.skipif(os.environ.get("OMR_SLOW") != "1",
                    reason="set OMR_SLOW=1 to run the real homr model (~100 s)")
def test_real_homr_recognises_a_printed_page():
    image = SAMPLES / "cwmrhondda_p2.png"
    if not image.exists():
        pytest.skip("staff sample missing")
    engine = HomrEngine(timeout=300)
    assert engine.available()
    result = engine.recognize(image.read_bytes(), filename=image.name)
    assert result.ok
    assert result.musicxml.startswith(b"<?xml")
    assert b"score-partwise" in result.musicxml[:500]
    assert result.partial is False
