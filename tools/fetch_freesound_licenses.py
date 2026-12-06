"""查询并固化 freesound 素材许可到 manifest。

1. 对给定 user 列表页滚动提取 sound id -> 许可（tooltip 图标/文字）；
2. 写 references/harmonica/licenses.json；
3. 把许可合并进各参考集 manifest.json 的条目（以 freesound 编号匹配 source 路径）。

用法: python tools/fetch_freesound_licenses.py user1 user2 ...
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import freesound_discover as fs  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "references" / "harmonica"
LICENSE_J = OUT / "licenses.json"
SETS = ("chromatic_C", "tremolo_C", "diatonic_C")

# 已知直连（无法从列表页拿到的）
FIXED = {
    "111385": "CC-BY 4.0 (NEDDYBLOWER, freesound #111385)",
    "111384": "CC-BY 4.0 (NEDDYBLOWER, freesound #111384)",
}


def block_licenses(url: str) -> dict[str, str]:
    try:
        html = fs.http_get(url)
    except Exception:
        return {}
    out = {}
    for b in re.split(r'data-sound-id="', html)[1:]:
        m = re.match(r"(\d+)", b)
        if not m:
            continue
        lic = re.search(r'title="License: ([^"]+)"', b[:8000])
        if lic:
            out[m.group(1)] = lic.group(1)
        else:
            icons = set(re.findall(r"bw-icon-(zero|by|nc|nd)\b", b[-4000:]))
            if "zero" in icons:
                out[m.group(1)] = "Creative Commons 0"
            elif "by" in icons and "nc" not in icons and "nd" not in icons:
                out[m.group(1)] = "Attribution"
    return out


def main() -> int:
    table = dict(FIXED)
    for u in sys.argv[1:]:
        page, empty = 1, 0
        while page <= 10 and empty < 2:
            res = block_licenses(f"https://freesound.org/people/{u}/sounds/?page={page}")
            if not res:
                empty += 1
                page += 1
                continue
            for sid, lic in res.items():
                table.setdefault(sid, f"{lic} ({u}, freesound #{sid})")
            page += 1
    LICENSE_J.write_text(json.dumps(table, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"许可表 {len(table)} 条 -> {LICENSE_J}")

    # 合并进 manifest
    def sid_of(path: str) -> str | None:
        m = re.search(r"\b(\d{4,8})\b", Path(path).name)
        return m.group(1) if m and len(m.group(1)) >= 5 else None

    for s in SETS:
        p = OUT / s / "manifest.json"
        if not p.exists():
            continue
        m = json.loads(p.read_text(encoding="utf-8"))
        for e in m["files"]:
            src = e.get("source") or ""
            if "freesound" not in e.get("license", ""):
                sid = None
                mm = re.search(r"(\d{4,8})[\._]", Path(src).name)
                if mm:
                    sid = mm.group(1)
                if sid and sid in table and e.get("license") in (None, "CC* (见各文件)"):
                    e["license"] = f"{table[sid]}"
        p.write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"已更新 {p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
