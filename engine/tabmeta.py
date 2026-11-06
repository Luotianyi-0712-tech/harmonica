"""Tab strings <-> structured position parts + the readable 吹孔位置 form.

Canonical tab strings (`1B`, `7Bs`, `3d-2`, `10b-1`, `OB4`) stay the engine's
internal representation. The user-facing form (display / copy / OMR text) uses
plain hole numbers with breath arrows and 升降 marks:

    `6B`   -> `6↑`      (吹 6 孔)
    `3D`   -> `3↓`      (吸 3 孔)
    `7Bs`  -> `7↑滑`    (吹 7 孔 + 滑键)
    `3d-2` -> `3↓弯2`   (吸 3 孔下弯 2 半音)
    `OB4`  -> `4超`     (4 孔超吹)

`readable_tab()` is the inverse of the readable-token parsing in
`engine.tabparse`, so copied text can be pasted back (reply-compatible).
"""
from __future__ import annotations

import re

_RE_CHROM = re.compile(r"^(\d{1,2})([BD])(s?)$")
_RE_TEN = re.compile(r"^(\d{1,2})([bd])(?:-(\d))?$")
_RE_OB = re.compile(r"^OB(\d{1,2})$")

_BREATH = {"b": "blow", "B": "blow", "d": "draw", "D": "draw"}


def tab_parts(tab: str | None) -> dict:
    """Structured position parts for a canonical tab string.

    Returns ``{"hole", "breath", "slide", "bend", "ob", "raw"}``; unknown or
    empty strings yield ``hole=None`` (callers render the raw value instead).
    """
    empty = {"hole": None, "breath": None, "slide": False, "bend": 0,
             "ob": False, "raw": tab or ""}
    if not tab:
        return empty
    m = _RE_OB.match(tab)
    if m:
        return {"hole": int(m.group(1)), "breath": "ob", "slide": False,
                "bend": 0, "ob": True, "raw": tab}
    m = _RE_CHROM.match(tab)
    if m:
        return {"hole": int(m.group(1)), "breath": _BREATH[m.group(2)],
                "slide": m.group(3) == "s", "bend": 0, "ob": False, "raw": tab}
    m = _RE_TEN.match(tab)
    if m:
        return {"hole": int(m.group(1)), "breath": _BREATH[m.group(2)],
                "slide": False, "bend": int(m.group(3) or 0), "ob": False,
                "raw": tab}
    return empty


def readable_tab(tab: str | None) -> str:
    """Canonical tab -> readable token (unknown tabs pass through unchanged)."""
    parts = tab_parts(tab)
    if parts["hole"] is None:
        return tab or "?"
    if parts["ob"]:
        return f"{parts['hole']}超"
    arrow = "↑" if parts["breath"] == "blow" else "↓"
    out = f"{parts['hole']}{arrow}"
    if parts["bend"]:
        out += f"弯{parts['bend']}"
    if parts["slide"]:
        out += "滑"
    return out
