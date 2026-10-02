"""Manual OMR smoke test: image -> MusicXML -> jianpu, print a quality summary.

Usage:  python tools/omr_smoke.py <image_or_pdf> [engine]
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine.jianpu import from_score, to_svg          # noqa: E402
from engine.omr import engine_status, recognize       # noqa: E402
from engine.parsing import parse_input                # noqa: E402
from engine.transpose import key_label, tonic_pc      # noqa: E402


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    path = Path(sys.argv[1])
    engine = sys.argv[2] if len(sys.argv) > 2 else None

    print("engine status:", engine_status())
    data = path.read_bytes()
    rep = recognize(data, filename=path.name, engine=engine)
    print("attempted:", rep.attempted)
    print("errors:", rep.errors)
    if not rep.ok:
        print("=> RECOGNITION FAILED")
        return 2

    xml = rep.result.musicxml
    print(f"=> engine={rep.result.engine}  musicxml={len(xml)} bytes")
    print("---- first 400 bytes of MusicXML ----")
    print(xml[:400].decode("utf-8", "replace"))

    score = parse_input(xml, "musicxml")
    print(f"\nvoices={len(score.voices)} meter={score.meter} "
          f"fifths={score.fifths} mode={score.mode}")
    print("key:", key_label(score.fifths, score.mode))
    for i, v in enumerate(score.voices):
        print(f"  voice[{i}] {v.name}: {len(v.notes)} notes")
        midis = [n.midi for n in v.notes[:12]]
        print(f"    first midi: {midis}")

    js = from_score(score, 0)
    print(f"\njianpu: {js.key_label} {js.meter} events={len(js.events)} "
          f"warnings={js.warnings}")
    digits = " ".join(e.degree + ("'" * e.oct if e.oct > 0 else "") +
                      ("." * -e.oct if e.oct < 0 else "") +
                      ("#" if e.acc == "#" else "b" if e.acc == "b" else "")
                      for e in js.events[:32])
    print("first 32 jianpu digits:", digits)

    out = path.with_suffix(".jianpu.svg")
    out.write_text(to_svg(js), encoding="utf-8")
    print("wrote", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
