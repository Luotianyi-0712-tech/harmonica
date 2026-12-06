"""SF2 音色库键位映射检查工具。

用途：解析 SF2 (SoundFont 2) 文件，输出每个 preset -> instrument -> zone 的
键位范围 (keyRange)、根音 (rootKey) 与采样文件名，用于核对采样库的音域覆盖
是否完整（例如口琴参考音频所需的 24 个半音）。

用法:
    python tools/sf2_map.py path/to/font.sf2 [--full]

只用标准库，无第三方依赖。
"""

from __future__ import annotations

import argparse
import struct
import sys
from dataclasses import dataclass, field


# ---- SF2 generator 操作码（只列用到的） ----
GEN_KEY_RANGE = 43
GEN_OVERRIDE_ROOT_KEY = 58
GEN_SAMPLE_ID = 53
GEN_INSTRUMENT = 41
GEN_SAMPLE_MODES = 54
END_OF_OPERATORS = 0


@dataclass
class Zone:
    key_lo: int = 0
    key_hi: int = 127
    root_key: int | None = None
    sample_id: int | None = None
    instrument_id: int | None = None
    loop_mode: int | None = None


@dataclass
class Instrument:
    name: str
    zones: list[Zone] = field(default_factory=list)


@dataclass
class Preset:
    name: str
    bank: int
    program: int
    zones: list[Zone] = field(default_factory=list)


def _chunks(buf: bytes, start: int, end: int):
    pos = start
    while pos + 8 <= end:
        cid = buf[pos:pos + 4]
        size = struct.unpack_from("<I", buf, pos + 4)[0]
        body_start = pos + 8
        body_end = body_start + size
        if body_end > end:
            break
        yield cid, buf[body_start:body_end]
        pos = body_end + (size & 1)  # RIFF 按偶数字节对齐


def parse_sf2(path: str, keep_samples: bool = False):
    buf = open(path, "rb").read()
    if buf[:4] != b"RIFF" or buf[8:12] != b"sfbk":
        raise ValueError(f"不是 SF2 文件: {path}")

    pdta: dict[bytes, bytes] = {}
    smpl_data: bytes | None = None
    for cid, body in _chunks(buf, 12, len(buf)):
        if cid == b"LIST":
            list_type = body[:4]
            if list_type == b"pdta":
                for sub_id, sub_body in _chunks(body, 4, len(body)):
                    pdta[sub_id] = sub_body
            elif list_type == b"sdta":
                if keep_samples:
                    for sub_id, sub_body in _chunks(body, 4, len(body)):
                        if sub_id == b"smpl":
                            smpl_data = sub_body
                            break

    def records(data: bytes, size: int):
        return [data[i:i + size] for i in range(0, len(data) - size + 1, size)]

    # shdr: 采样表
    samples = []
    for rec in records(pdta[b"shdr"], 46):
        name = rec[:20].split(b"\x00")[0].decode("ascii", "replace")
        start, end, loop_s, loop_e, rate = struct.unpack_from("<IIIII", rec, 20)
        orig_pitch, pitch_corr = struct.unpack_from("<Bb", rec, 40)
        samples.append({
            "name": name, "rate": rate,
            "start": start, "end": end, "loop": (loop_s, loop_e),
            "root": orig_pitch, "corr": pitch_corr,
        })

    # 通用 bag/gen/mod 解析
    def parse_bags(gen_chunk: bytes, mod_chunk: bytes, bag_chunk: bytes):
        gens = []
        for rec in records(gen_chunk, 4):
            op, val = struct.unpack("<Hh", rec)
            gens.append((op, val))
        bags = []
        for rec in records(bag_chunk, 4):
            gen_ndx, mod_ndx = struct.unpack("<HH", rec)
            bags.append(gen_ndx)
        return gens, bags

    def build_zones(gen_chunk, mod_chunk, bag_chunk, terminal_gen):
        gens, bag_ndx = parse_bags(gen_chunk, mod_chunk, bag_chunk)
        zones = []
        for i in range(len(bag_ndx) - 1):  # 最后一个 bag 是终端
            z = Zone()
            for op, val in gens[bag_ndx[i]:bag_ndx[i + 1]]:
                if op == GEN_KEY_RANGE:
                    z.key_lo = val & 0xFF
                    z.key_hi = (val >> 8) & 0xFF
                elif op == GEN_OVERRIDE_ROOT_KEY:
                    z.root_key = val
                elif op == GEN_SAMPLE_ID:
                    z.sample_id = val
                elif op == GEN_INSTRUMENT:
                    z.instrument_id = val
                elif op == GEN_SAMPLE_MODES:
                    z.loop_mode = val
            zones.append(z)
        return zones

    # inst / ibag / igen：instrument zones 按 inst 头的 bagNdx 划分归属
    insts = []
    inst_bag = []
    for rec in records(pdta[b"inst"], 22):
        name = rec[:20].split(b"\x00")[0].decode("ascii", "replace")
        bag_ndx = struct.unpack_from("<H", rec, 20)[0]
        insts.append(Instrument(name=name))
        inst_bag.append(bag_ndx)
    izones = build_zones(pdta[b"igen"], pdta[b"imod"], pdta[b"ibag"], None)
    for i in range(len(inst_bag) - 1):  # 最后一条是终端记录
        for z in izones[inst_bag[i]:inst_bag[i + 1]]:
            insts[i].zones.append(z)

    # phdr / pbag / pgen：preset zones 按 phdr 头的 bagNdx 划分归属
    presets = []
    preset_bag = []
    for rec in records(pdta[b"phdr"], 38):
        name = rec[:20].split(b"\x00")[0].decode("ascii", "replace")
        program, bank, bag_ndx = struct.unpack_from("<HHH", rec, 20)
        presets.append(Preset(name=name, bank=bank, program=program))
        preset_bag.append(bag_ndx)
    pzones = build_zones(pdta[b"pgen"], pdta[b"pmod"], pdta[b"pbag"], None)
    for i in range(len(preset_bag) - 1):
        for z in pzones[preset_bag[i]:preset_bag[i + 1]]:
            presets[i].zones.append(z)

    return presets, insts, samples, smpl_data


def extract_samples(path: str, program: int, bank: int, out_dir: str) -> list[str]:
    """无损导出 preset 的全部原始采样为 WAV（保留采样率）。"""
    import wave as _wave
    from pathlib import Path

    presets, insts, samples, smpl = parse_sf2(path, keep_samples=True)
    if smpl is None:
        raise ValueError("SF2 未含 sdta/smpl 数据（可能是 SF3 压缩包）")
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    target = next((p for p in presets
                   if p.name != "EOP" and p.program == program and p.bank == bank), None)
    if target is None:
        raise ValueError(f"找不到 preset bank={bank} program={program}")
    inst_ids = {z.instrument_id for z in target.zones if z.instrument_id is not None}
    written = []
    seen: set[int] = set()
    for iid in inst_ids:
        for z in insts[iid].zones:
            if z.sample_id is None or z.sample_id >= len(samples) or z.sample_id in seen:
                continue
            seen.add(z.sample_id)
            s = samples[z.sample_id]
            root = z.root_key if z.root_key is not None else s["root"]
            base = f"gm_{s['name'].strip().replace(' ', '_')[:40]}_r{root:03d}"
            # 起音段与循环体分开导出（供循环感知合成）
            loop_s, loop_e = s["loop"]
            if loop_e > loop_s > 0 and loop_e <= s["end"]:
                segs = [(f"{base}_atk.wav", s["start"], loop_s),
                        (f"{base}_loop.wav", loop_s, loop_e)]
            else:
                segs = [(f"{base}_atk.wav", s["start"], s["end"])]
            for name, a, b in segs:
                data = smpl[a * 2:b * 2]  # 16-bit PCM
                with _wave.open(str(out / name), "wb") as w:
                    w.setnchannels(1)
                    w.setsampwidth(2)
                    w.setframerate(s["rate"])
                    w.writeframes(data)
                written.append(str(out / name))
    return written


NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def midi_name(n: int) -> str:
    return f"{NOTE_NAMES[n % 12]}{n // 12 - 1}"


def coverage_map(inst: Instrument, samples) -> dict[int, list]:
    """rootKey -> [(sample_name, key_lo, key_hi, loop_mode)]"""
    cov: dict[int, list] = {}
    for z in inst.zones:
        if z.sample_id is None or z.sample_id >= len(samples):
            continue
        s = samples[z.sample_id]
        root = z.root_key if z.root_key is not None else s["root"]
        cov.setdefault(root, []).append((s["name"], z.key_lo, z.key_hi, z.loop_mode))
    return cov


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sf2")
    ap.add_argument("--full", action="store_true", help="打印每个 zone 明细")
    ap.add_argument("--extract", type=int, metavar="PROGRAM",
                    help="无损导出该 program 号 preset 的全部采样为 WAV")
    ap.add_argument("--bank", type=int, default=0)
    ap.add_argument("--out", help="导出目录")
    args = ap.parse_args()

    if args.extract is not None:
        files = extract_samples(args.sf2, args.extract, args.bank, args.out or ".")
        print(f"导出 {len(files)} 个采样 -> {args.out}")
        return 0

    presets, insts, samples, _ = parse_sf2(args.sf2)
    print(f"== {args.sf2} ==")
    print(f"presets: {len(presets)}, instruments: {len(insts)}, samples: {len(samples)}")

    inst_by_id = insts
    for p in presets:
        if p.name == "EOP":
            continue
        print(f"\n[preset] bank={p.bank} prog={p.program} {p.name!r}  ({len(p.zones)} zones)")
        for z in p.zones:
            if z.instrument_id is None or z.instrument_id >= len(inst_by_id):
                continue
            inst = inst_by_id[z.instrument_id]
            cov = coverage_map(inst, samples)
            roots = sorted(cov)
            if roots:
                span = f"roots {midi_name(roots[0])}..{midi_name(roots[-1])} ({len(roots)} roots)"
            else:
                span = "no zones"
            print(f"  instrument {inst.name!r}: {len(inst.zones)} zones, {span}")
            if args.full:
                for r in roots:
                    for name, lo, hi, loop in cov[r]:
                        print(f"    root={midi_name(r)} ({r})  keys {lo}-{hi} ({midi_name(lo)}-{midi_name(hi)})"
                              f"  loop={loop}  sample={name}")

    # 采样音高覆盖汇总（按 rootKey 去重）
    roots = sorted({s["root"] for s in samples if s["root"] > 0})
    if roots:
        print(f"\nsample root keys: {len(roots)} 个")
        missing = [n for n in range(roots[0], roots[-1] + 1) if n not in set(roots)]
        print(f"  范围 {midi_name(roots[0])}..{midi_name(roots[-1])}")
        print(f"  缺失半音: {', '.join(midi_name(n) for n in missing) if missing else '无'}")


if __name__ == "__main__":
    sys.exit(main())
