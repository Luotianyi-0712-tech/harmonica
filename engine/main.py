"""CLI entry point: python -m engine.main <score-file> [options]."""
from __future__ import annotations

import argparse
import sys

from .model import EngineError
from .pipeline import Options, convert
from .tables import note_name

_FMT_BY_EXT = {"musicxml": "musicxml", "xml": "musicxml", "mid": "midi",
               "midi": "midi", "abc": "abc"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="engine", description="口琴谱转换引擎")
    parser.add_argument("input", help="乐谱文件（.musicxml/.xml/.mid/.midi/.abc）")
    parser.add_argument("--backend", choices=["chromatic", "diatonic", "tremolo"],
                        default="chromatic")
    parser.add_argument("--bend-level", choices=["L1", "L2"], default="L2")
    parser.add_argument("--overblow", action="store_true")
    parser.add_argument("--transpose", type=int, default=0, help="转调半音数（如 2 = C→D）")
    parser.add_argument("--key-adaptation", default=None,
                        help="按指定调琴照吹（如 G），音高不变")
    parser.add_argument("--suggest-adaptation", action="store_true",
                        help="输出换琴/换把位候选建议")
    parser.add_argument("--fmt", choices=["musicxml", "midi", "abc"], default=None)
    args = parser.parse_args(argv)

    fmt = args.fmt or _FMT_BY_EXT.get(args.input.rsplit(".", 1)[-1].lower())
    if fmt is None:
        print("无法识别文件格式，请用 --fmt 指定", file=sys.stderr)
        return 2
    try:
        with open(args.input, "rb") as f:
            data = f.read()
        opts = Options(backend=args.backend, bend_level=args.bend_level,
                       overblow=args.overblow, transpose_semitones=args.transpose,
                       apply_key_adaptation=args.key_adaptation,
                       suggest_adaptation=args.suggest_adaptation)
        result = convert(data, fmt, opts)
    except EngineError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 1

    print(f"标题：{result.score.title or '(无)'}")
    print(f"目标调：{result.key_label}    后端：{result.harp_note}")
    print("旋律（音名 -> tab）：")
    for name, tab in zip(result.note_names, result.tabs):
        print(f"  {name:>4} -> {tab}")
    if result.bends:
        print("弯音点：")
        for b in result.bends:
            print(f"  {note_name(b.note_midi)}: {b.tab}（{b.technique}，第 {b.measure} 小节）")
    if result.substitutions:
        print("改音点：")
        for s in result.substitutions:
            print(f"  {note_name(s.original_midi)} -> {note_name(s.replaced_midi)}"
                  f"（{s.reason}，第 {s.measure} 小节）")
    if result.decompositions:
        print("拆解点：")
        for d in result.decompositions:
            print(f"  {d.action}（第 {d.measure} 小节）{d.detail}")
    for w in result.warnings:
        print(f"警告：{w}")
    for s in result.suggestions:
        print(f"建议：{s}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
