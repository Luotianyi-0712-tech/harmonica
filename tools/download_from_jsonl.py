"""按 probe2.py 产出的 JSONL 批量下载 freesound 预览并转 WAV。

用法: python tools/download_from_jsonl.py <series.jsonl> <out_dir> [--filter 部分标题]
"""
import json
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")


def fetch(url: str, out: Path) -> bool:
    if out.exists() and out.stat().st_size > 1000:
        return True
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                out.write_bytes(r.read())
            return True
        except Exception as exc:  # noqa: BLE001
            print(f"  retry {attempt}: {exc}", flush=True)
            time.sleep(1.5)
    return False


def main() -> int:
    jl, out_dir = Path(sys.argv[1]), Path(sys.argv[2])
    title_filter = sys.argv[3] if len(sys.argv) > 3 else ""
    out_dir.mkdir(parents=True, exist_ok=True)

    rows = [json.loads(line) for line in jl.read_text(encoding="utf-8").splitlines() if line.strip()]
    for r in rows:  # mp3 字段可能是字符串或单元素列表，统一成字符串
        if isinstance(r.get("mp3"), list):
            r["mp3"] = r["mp3"][0] if r["mp3"] else None
    rows = [r for r in rows if r.get("mp3") and (not title_filter or title_filter.lower() in r["title"].lower())]
    print(f"待下载 {len(rows)} 条", flush=True)

    ok = fail = 0
    for r in rows:
        mp3_url = r["mp3"]
        hq = mp3_url.replace("-lq.mp3", "-hq.mp3")
        safe = re.sub(r"[^A-Za-z0-9]+", "_", r["title"])[:60].strip("_")
        mp3_path = out_dir / f"{r['id']}_{safe}.mp3"
        wav_path = mp3_path.with_suffix(".wav")
        if wav_path.exists() and wav_path.stat().st_size > 1000:
            ok += 1
            continue
        if fetch(hq, mp3_path):
            try:
                subprocess.run(
                    ["ffmpeg", "-y", "-loglevel", "error", "-i", str(mp3_path),
                     "-ar", "44100", "-ac", "1", "-c:a", "pcm_s16le", str(wav_path)],
                    check=True)
                ok += 1
                print(f"ok  {r['id']} {r['title']}", flush=True)
            except Exception as exc:  # noqa: BLE001
                fail += 1
                print(f"转换失败 {r['id']}: {exc}", flush=True)
        else:
            fail += 1
            print(f"下载失败 {r['id']} {r['title']}", flush=True)
    print(f"完成 ok={ok} fail={fail}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
