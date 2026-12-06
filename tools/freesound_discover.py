"""发现并抓取 freesound 上的口琴逐音采样（参考音频素材）。

用途：
1. 遍历指定用户的 sounds 列表页，抽取每个声音的 id / 标题 / 时长 / 预览 URL；
2. 抓取声音详情页的描述与标签（上传者常在描述里写明音名）；
3. 下载 hq mp3 预览并用 ffmpeg 转成 WAV（原始 WAV 下载需登录，预览公开可取）。

用法:
    python tools/freesound_discover.py --user CBeeching --out <dir>
    python tools/freesound_discover.py --ids 116929 116937 --out <dir>

只依赖标准库 + ffmpeg（命令行）。
"""

from __future__ import annotations

import argparse
import http.client
import json
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")


def http_get(url: str, retries: int = 3) -> str:
    last: Exception | None = None
    for _ in range(retries):
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                return resp.read().decode("utf-8", "replace")
        except http.client.IncompleteRead as exc:  # 连接被截断，尽量用已读部分
            return exc.partial.decode("utf-8", "replace")
        except Exception as exc:  # noqa: BLE001
            last = exc
            time.sleep(1.5)
    raise RuntimeError(f"GET 失败 {url}: {last}")


def parse_player_blocks(html: str) -> list[dict]:
    """从搜索/用户列表页 HTML 中抽取 data-* 元数据。"""
    out = []
    for m in re.finditer(r'<div[^>]*data-sound-id="(\d+)"[^>]*>', html):
        tag = m.group(0)
        def grab(name: str) -> str | None:
            mm = re.search(rf'data-{name}="([^"]*)"', tag)
            return mm.group(1) if mm else None
        out.append({
            "id": m.group(1),
            "username": grab("username"),
            "title": grab("title"),
            "duration": float(grab("duration") or 0),
            "samplerate": float(grab("samplerate") or 0),
            "mp3": grab("mp3"),
            "ogg": grab("ogg"),
        })
    return out


def parse_sound_page(html: str) -> dict:
    """详情页：标题、描述、标签、许可。"""
    def text_of(pattern: str) -> str | None:
        mm = re.search(pattern, html, re.S)
        if not mm:
            return None
        txt = re.sub(r"<[^>]+>", " ", mm.group(1))
        return re.sub(r"\s+", " ", txt).strip()

    title = text_of(r"<title>([^<]+)</title>")
    desc = text_of(r'id="soundDescriptionSection"[\s\S]*?<div[^>]*>([\s\S]*?)</div>')
    if desc is None:
        desc = text_of(r'itemprop="description"[^>]*>([\s\S]*?)</div>')
    tags = re.findall(r'/search/\?q=%22?tag%3A([^"&]+)', html)
    lic = text_of(r'title="License: ([^"]+)"')
    return {"title": title, "description": desc, "tags": sorted(set(tags)), "license": lic}


def list_user_sounds(username: str, max_pages: int = 10) -> list[dict]:
    sounds, seen = [], set()
    for page in range(1, max_pages + 1):
        url = f"https://freesound.org/people/{username}/sounds/?page={page}"
        html = http_get(url)
        blocks = parse_player_blocks(html)
        fresh = [b for b in blocks if b["id"] not in seen]
        if not fresh:
            break
        for b in fresh:
            seen.add(b["id"])
        sounds.extend(fresh)
        print(f"  page {page}: +{len(fresh)} (total {len(sounds)})", file=sys.stderr)
    return sounds


def search_sounds(query: str, max_pages: int = 5) -> list[dict]:
    sounds, seen = [], set()
    q = urllib.parse.quote_plus(query)
    for page in range(1, max_pages + 1):
        html = http_get(f"https://freesound.org/search/?q={q}&page={page}")
        blocks = parse_player_blocks(html)
        fresh = [b for b in blocks if b["id"] not in seen]
        if not fresh:
            break
        for b in fresh:
            seen.add(b["id"])
        sounds.extend(fresh)
    return sounds


def download_preview(sound: dict, out_dir: Path) -> Path | None:
    """下载 hq mp3 预览并转 44.1kHz 16bit 单声道 WAV。"""
    if not sound.get("mp3"):
        return None
    hq = sound["mp3"].replace("-lq.mp3", "-hq.mp3")
    mp3_path = out_dir / f"{sound['id']}.mp3"
    wav_path = out_dir / f"{sound['id']}.wav"
    if not mp3_path.exists():
        req = urllib.request.Request(hq, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                mp3_path.write_bytes(resp.read())
        except Exception as exc:  # noqa: BLE001
            print(f"  !! {sound['id']} 预览下载失败: {exc}", file=sys.stderr)
            return None
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(mp3_path),
         "-ar", "44100", "-ac", "1", "-c:a", "pcm_s16le", str(wav_path)],
        check=True,
    )
    return wav_path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--user", help="freesound 用户名")
    ap.add_argument("--search", help="按关键词搜索 freesound")
    ap.add_argument("--sound-user", default="CBeeching",
                    help="详情页 URL 用的用户名（默认 CBeeching）")
    ap.add_argument("--ids", nargs="*", type=int, help="指定声音 ID")
    ap.add_argument("--filter", default="harmonica", help="标题过滤关键词（默认 harmonica）")
    ap.add_argument("--out", required=True)
    ap.add_argument("--download", action="store_true", help="下载预览并转 WAV")
    ap.add_argument("--meta", action="store_true", help="抓取详情页描述/标签")
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    sounds: list[dict] = []
    if args.user:
        sounds += list_user_sounds(args.user)
    if args.search:
        sounds += search_sounds(args.search)
    if args.ids:
        for sid in args.ids:
            sounds.append({"id": str(sid), "title": None, "duration": 0.0,
                           "samplerate": 0.0, "mp3": None, "ogg": None})

    if args.filter and sounds:
        key = args.filter.lower()
        sounds = [s for s in sounds
                  if (s.get("title") and key in s["title"].lower()) or not s.get("title")]

    print(f"命中 {len(sounds)} 条", file=sys.stderr)

    for s in sounds:
        user = s.get("username") or args.sound_user
        if args.meta:
            try:
                s.update(parse_sound_page(
                    http_get(f"https://freesound.org/people/{user}/sounds/{s['id']}/")))
            except Exception as exc:  # noqa: BLE001
                s["page_error"] = str(exc)
        if args.download:
            # 预览 URL 缺失时从详情页补齐
            if not s.get("mp3"):
                html = http_get(f"https://freesound.org/people/{user}/sounds/{s['id']}/")
                mm = re.search(r'https://cdn\.freesound\.org/previews/\d+/\d+_\d+-lq\.mp3', html)
                if mm:
                    s["mp3"] = mm.group(0)
            path = download_preview(s, out)
            s["wav"] = str(path) if path else None

    (out / "discovery.json").write_text(
        json.dumps(sounds, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"已写入 {out / 'discovery.json'}", file=sys.stderr)
    for s in sounds:
        print(f"{s['id']}  {s.get('duration', 0):6.2f}s  {s.get('title')!r}"
              + (f"  lic={s.get('license')}" if s.get("license") else ""))
        if s.get("description"):
            print(f"      desc: {s['description'][:160]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
