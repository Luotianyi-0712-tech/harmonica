#!/usr/bin/env python
"""Regenerate golden jianpu SVGs from the f01-f12 fixture corpus.

Usage:
    .venv/bin/python tests/fixtures/jianpu/update_golden.py

Review the printed diff before committing; golden files are deterministic (no
timestamps, no randomness) and compare byte-for-byte in
``tests/test_jianpu_fixtures.py``.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

from engine.jianpu import layout_all, to_svg       # noqa: E402
from loader import build_jianpu, cases, load       # noqa: E402

GOLDEN = ROOT / "tests" / "golden" / "jianpu"


def main() -> int:
    GOLDEN.mkdir(parents=True, exist_ok=True)
    written = []
    for i in range(1, 12):
        name = f"f{i:02d}"
        js = build_jianpu(cases(load(name))[0])
        svg = to_svg(js)
        (GOLDEN / f"{name}.svg").write_text(svg, encoding="utf-8")
        written.append(name)
    js = build_jianpu(cases(load("f12"))[0])
    pages = layout_all(js)
    meta = {
        "events": len(js.events),
        "measures": len(js.measure_list),
        "pages": len(pages),
        "hitboxes": sum(len(p["hitboxes"]) for p in pages),
        "page1_sha256": hashlib.sha256(to_svg(js).encode("utf-8")).hexdigest(),
    }
    (GOLDEN / "f12.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    written.append("f12 (structural hash)")
    print("golden written:", ", ".join(written))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
