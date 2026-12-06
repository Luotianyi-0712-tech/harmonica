"""构建口琴参考音频集（半音阶 / 复音 / 十孔）。

职责：
1. 采集所有真实素材目录的单音候选（用 YIN 实测 F0 定音，不信文件名）；
2. 为每个目标音挑选最佳真实录音（音分误差小、时长合适、置信度高）；
3. 统一处理：去静音 → 淡入淡出 → 峰值归一化 → 定长；
4. 复音组：按「双簧片失谐拍频」物理模型从真实样本派生（manifest 中标注 derived）；
5. 输出 manifest.json（每个文件的来源、许可、实测 F0、音分误差、处理步骤）。

用法:
    python tools/build_harmonica_refs.py                # 全量构建
    python tools/build_harmonica_refs.py --set chromatic_C
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import wave
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
from scipy.signal import resample_poly

sys.path.insert(0, str(Path(__file__).parent))
from f0_track import hz_to_midi, midi_to_name, read_wav, segment_notes, steady_from_frames, yin_f0_track  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "references" / "harmonica" / "_sources"
OUT = ROOT / "references" / "harmonica"

SR = 44100
TARGET_LEN = 2.5          # 输出定长（秒）
FADE = 0.03               # 淡入淡出（秒）
MAX_CENTS_ERR = 20.0      # 候选样本允许的最大音分误差
TREMOLO_TOTAL_CENTS = 24.0  # 复音双簧片总失谐（±12 音分，≈4.5Hz@C4 拍频）

NOTE_FILES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def note_to_midi(name: str) -> int:
    """'C#4' -> 61"""
    pc = name[:-1]
    octv = int(name[-1])
    return NOTE_FILES.index(pc) + (octv + 1) * 12


@dataclass
class Candidate:
    path: str
    name: str
    f0: float
    midi: float
    cents: float
    conf: float
    duration: float
    note_len: float
    single: bool
    collection: str
    license: str
    provenance: str


# 各素材目录的许可与出处（用于 manifest）
COLLECTIONS = {
    "gm_harmonica": ("自由使用（GeneralUser GS 许可 v2.0）", "GeneralUser GS v2.0.3 prog 22 Harmonica 预设原始采样（schristiancollins.com / github.com/mrbumpy409/GeneralUser-GS）"),
    "repos/leeoskar": ("CC0-1.0", "freesound→github.com/NeoSoundFonts/SimonePiervergili-LeeOskar (Lee Oskar C 调十孔口琴逐音录音, Simone Piervergili)"),
    "repos/hohnersilver": ("CC0-1.0", "github.com/NeoSoundFonts/SimonePiervergili-HohnerSilverstar (Hohner Silverstar C 调十孔逐音录音)"),
    "repos/unknownharp": ("CC0-1.0", "github.com/NeoSoundFonts/SimonePiervergili-UnknownHarmonica"),
    "repos/fenderblues": ("CC0-1.0", "github.com/NeoSoundFonts/SimonePiervergili-FenderBluesDeluxe (C 调十孔逐音录音)"),
    "repos/msbluesharp": ("CC0-1.0", "github.com/NeoSoundFonts/SimonePiervergili-HohnerMSBluesHarp (A 调十孔逐音录音)"),
    "repos/basicharp": ("CC0-1.0", "github.com/michael02022/basic-harmonica"),
    "jeffg": ("CC0-1.0", "freesound.org/people/j_e_f_f_g (Harmonica multisample notes, 列表页许可图标核验)"),
    "freesound_raw": ("按文件见 licenses.json/各文件页", "freesound.org"),
    "freesound_raw2": ("按文件见 licenses.json/各文件页", "freesound.org"),
    "cbeeching": ("CC0-1.0", "freesound.org/people/CBeeching (Chromatic Harmonica 系列)"),
    "scale_slices_a": ("CC-BY 4.0", "freesound.org/s/111385 NEDDYBLOWER, Hohner Chromatica 263 半音阶琶音切片"),
    "scale_slices_b": ("CC-BY 4.0", "freesound.org/s/111384 NEDDYBLOWER, 半音阶上行/下行乐句切片"),
    "thesoundfontmaker": ("见来源页", "musical-artifacts.com/artifacts/2633 (TheSoundfontMaker harmonica soundfont)"),
}


def measure(path: Path, collection: str) -> Candidate | None:
    try:
        x, sr = read_wav(str(path))
    except Exception:  # noqa: BLE001
        return None
    if np.abs(x).max() < 0.02:
        return None
    frames = yin_f0_track(x, sr)
    f0, conf = steady_from_frames(frames)
    if f0 <= 0 or conf < 0.5:
        return None
    # 单音判定：帧级切分 <=2 段且时长 <=12s，视为干净单音素材
    segs = segment_notes(frames, sr)
    single = len(segs) <= 2 and len(x) / sr <= 12.0
    # 有效音符时长（阈值以上能量的总时长）
    act = np.abs(x) > 0.05 * np.abs(x).max()
    note_len = float(act.sum()) / sr
    midi = hz_to_midi(f0)
    _name, cents = midi_to_name(midi)
    lic, prov = COLLECTIONS.get(collection, ("unknown", collection))
    return Candidate(
        path=str(path), name=path.name, f0=round(f0, 2), midi=round(midi, 3),
        cents=round(cents, 1), conf=round(conf, 2),
        duration=round(len(x) / sr, 2), note_len=round(note_len, 2), single=single,
        collection=collection, license=lic, provenance=prov,
    )


CACHE_VERSION = 3
COLLECTION_DIRS = {
    # 目录名 -> (子目录时) 前缀推导规则见 _collection_of
}
# 打击乐/释放尾等非音高素材，直接排除
EXCLUDE_PATTERNS = ("Crash", "Hat", "Ride", "Cymbal", "Blues Vib", "_r_wav", "Voice", "Hi_Hat", "ClickSound")


def _collection_of(f: Path) -> str | None:
    rel = f.relative_to(SRC)
    if any(pat.lower() in f.name.lower() for pat in EXCLUDE_PATTERNS):
        return None
    top = rel.parts[0].lower()
    if top == "repos" and len(rel.parts) >= 2:
        return f"repos/{rel.parts[1]}"
    if top in ("gm_harmonica", "scale_slices_a", "scale_slices_b", "cbeeching",
               "freesound_raw", "freesound_raw2", "jeffg"):
        return top
    if top == "thesoundfontmaker":
        return None if f.name.startswith(("harmonica", "Voice")) else top
    return None


def write_wav(path: Path, x: np.ndarray, sr: int = SR) -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())


def extract_target_window(x: np.ndarray, sr: int, f0_target: float,
                          target_len: float = TARGET_LEN) -> np.ndarray:
    """截取与目标音最匹配的稳态段（优先），失败则回退到去静音后的起始段。

    针对乐句型素材：不能简单取文件开头，否则可能切到别的音。
    """
    want = int(target_len * sr)
    frames = yin_f0_track(x, sr)
    segs = segment_notes(frames, sr)
    target_midi = hz_to_midi(f0_target)
    best = None
    for s in segs:
        if s["end"] - s["start"] < 0.6:
            continue
        err = abs(s["midi"] - target_midi)
        if err <= 0.35 and (best is None or err < best[0]):
            best = (err, s)
    if best:
        # 从目标段起点前 0.08s 开始（保留起音），不足则向后取
        start = max(0, int((best[1]["start"] - 0.08) * sr))
        if start + want > len(x):
            start = max(0, len(x) - want)
        return x[start:start + want]
    # 回退：去静音 + 只取目标长度（必须截断，防止后续 normalize 从乐句头部错误取窗）
    thr = 0.02 * np.abs(x).max()
    idx = np.where(np.abs(x) > thr)[0]
    if len(idx):
        a = max(0, idx[0] - int(0.02 * sr))
        x = x[a:]
    return x[:want]


def normalize(x: np.ndarray, sr: int, target_len: float = TARGET_LEN) -> np.ndarray:
    """定长 -> 淡入淡出 -> 峰值归一化(-3dBFS)。"""
    want = int(target_len * sr)
    if len(x) >= want:
        x = x[:want]
    else:
        x = np.concatenate([x, np.zeros(want - len(x))])
    # 淡入淡出
    n_fade = int(FADE * sr)
    if len(x) > 2 * n_fade:
        x[:n_fade] *= np.linspace(0, 1, n_fade)
        x[-n_fade:] *= np.linspace(1, 0, n_fade)
    # 归一化
    peak = np.abs(x).max()
    if peak > 0:
        x = x * (10 ** (-3 / 20) / peak)
    return x


def resample_tune(x: np.ndarray, sr: int, cents: float) -> np.ndarray:
    """按音分做带限重采样变调（时长随之微变，此处用于双簧片失谐）。"""
    ratio = 2 ** (cents / 1200.0)
    n_out = int(len(x) / ratio)
    t_out = np.arange(n_out) * ratio
    return np.interp(t_out, np.arange(len(x)), x)


def make_tremolo(x: np.ndarray, sr: int, f0: float, total_cents: float = TREMOLO_TOTAL_CENTS) -> np.ndarray:
    """双簧片模型：两份相差 total_cents 音分的真实样本叠加，产生拍频。

    拍频 ≈ f0 * (2^(total_cents/1200) - 1)；24 音分 @ C4(262Hz) ≈ 4.5Hz，
    @ C5 ≈ 9Hz，符合复音口琴常见拍频范围。
    """
    half = total_cents / 2.0
    a = resample_tune(x, sr, -half)
    b = resample_tune(x, sr, +half)
    n = min(len(a), len(b))
    # 轻微电平差与相位差，避免完美对称的调制
    y = 0.52 * a[:n] + 0.48 * np.concatenate([np.zeros(int(0.004 * sr)), b[:n - int(0.004 * sr)]])
    return y


def pick_ranked(cands: list[Candidate], midi_target: int, prefer: list[str] | None = None,
                max_dur: float = 30.0, only: list[str] | None = None) -> list[Candidate]:
    # 两阶段：先 ±0.2 半音（音高最近），无结果则放宽到 ±0.5 半音（仍可音高校正）
    for window in (0.2, 0.5):
        pool = [c for c in cands
                if abs(c.midi - midi_target) <= window and c.duration <= max_dur
                and (only is None or c.collection in only)]
        if pool:
            break
    singles = [c for c in pool if c.single]
    if singles:
        pool = singles  # 优先干净单音素材

    def score(c: Candidate) -> tuple:
        pref_rank = prefer.index(c.collection) if prefer and c.collection in prefer else len(prefer or [])
        # 质量优先：有效音符 ≥1.2s 无罚；0.6–1.2s 罚 1；<0.6s 罚 2
        short_pen = 0 if c.note_len >= 1.2 else (1 if c.note_len >= 0.6 else 2)
        return (short_pen, pref_rank, abs(c.cents), -c.conf, c.duration)
    return sorted(pool, key=score)


# 各参考集的目标音与来源优先级
SETUP = {
    "chromatic_C": {
        "desc": "半音阶口琴 C 调，24 个半音 C4–B5（真实录音）",
        "notes": [f"{NOTE_FILES[i % 12]}{4 + i // 12}" for i in range(24)],
        # 半音阶音色优先（CBeeching 为半音阶口琴录音），其次逐音多样本库
        "prefer": ["cbeeching", "jeffg", "repos/leeoskar", "repos/hohnersilver",
                   "repos/msbluesharp", "repos/fenderblues", "repos/unknownharp",
                   "repos/basicharp", "freesound_raw2",
                   "freesound_raw", "thesoundfontmaker"],
    },
    "tremolo_C": {
        "desc": "复音口琴 C 调，24 个半音 C4–B5（双簧片拍频模型派生自真实样本）",
        "notes": [f"{NOTE_FILES[i % 12]}{4 + i // 12}" for i in range(24)],
        "prefer": ["jeffg", "repos/leeoskar", "repos/hohnersilver", "repos/msbluesharp",
                   "repos/basicharp", "freesound_raw2",
                   "cbeeching", "freesound_raw", "thesoundfontmaker"],
    },
    "gm_C": {
        "desc": "GM 统一音色对照集：GeneralUser GS 口琴预设（prog 22）全 24 半音——"
                "同一来源 6 个根音采样 + 精确变调，音色一致性优于真实录音拼贴集，"
                "供模板匹配作对照/兜底",
        "notes": [f"{NOTE_FILES[i % 12]}{4 + i // 12}" for i in range(24)],
        "prefer": ["gm_harmonica"],
        "only_collections": ["gm_harmonica"],
    },
    "diatonic_C": {
        "desc": "十孔口琴 C 调（Richter），吹吸 20 音（吹音优先 C 调十孔真实录音）",
        "notes": [],
        "prefer": ["repos/leeoskar", "repos/hohnersilver", "repos/fenderblues",
                   "repos/unknownharp", "repos/msbluesharp", "repos/basicharp",
                   "jeffg", "freesound_raw2", "cbeeching",
                   "freesound_raw", "thesoundfontmaker"],
    },
}

# C 调十孔（Richter）吹/吸表：hole, 动作, 音名
DIATONIC_C = [
    (1, "blow", "C4"), (1, "draw", "D4"),
    (2, "blow", "E4"), (2, "draw", "G4"),
    (3, "blow", "G4"), (3, "draw", "B4"),
    (4, "blow", "C5"), (4, "draw", "D5"),
    (5, "blow", "E5"), (5, "draw", "F5"),
    (6, "blow", "G5"), (6, "draw", "A5"),
    (7, "blow", "C6"), (7, "draw", "B5"),
    (8, "blow", "E6"), (8, "draw", "D6"),
    (9, "blow", "G6"), (9, "draw", "F6"),
    (10, "blow", "C7"), (10, "draw", "A6"),
]


def build(set_name: str, cands: list[Candidate], out_root: Path) -> dict:
    setup = SETUP[set_name]
    out_dir = out_root / set_name
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = {"set": set_name, "desc": setup["desc"], "files": [], "missing": []}

    if set_name == "diatonic_C":
        targets = [(note_to_midi(note), note, f"{h}-{a}", f"hole{h:02d}_{a}_{note.replace('#', 's')}",
                    {"hole": h, "action": a})
                   for (h, a, note) in DIATONIC_C]
    else:
        targets = [(note_to_midi(n), n, n, n.replace('#', 's'), {}) for n in setup["notes"]]

    for midi_target, note, key, out_stem, extra in targets:
        target_f0 = 440.0 * 2 ** ((midi_target - 69) / 12)

        def produce(c: Candidate, derived: bool, transpose_c: float = 0.0) -> tuple | None:
            """渲染一个候选 -> 写盘 -> 自检（音名相等 + 音分容差 + 分段混音比）。

            返回 (check_cents, 处理步骤) 或 None（自检失败，成品已删除）。
            transpose_c: 额外变调（音分，用于 GM 最近根音覆盖全键位）。
            """
            steps = []
            x, sr = read_wav(c.path)
            if sr != SR:
                x = resample_poly(x, SR, sr).astype(np.float64)
                sr = SR
            steps.append("resample-44.1k")
            # 截取稳态窗；变调情形目标音还没出现，先按源音自己的稳态窗截取
            seek_f0 = c.f0 if transpose_c else target_f0
            x = extract_target_window(x, sr, seek_f0)
            steps.append("extract-steady-window")
            # 校正量以实际窗的实测基频为准（样本可能带颤音/_detune，整文件中位不可靠）
            fw, cw = steady_from_frames(yin_f0_track(x, sr))
            if fw <= 0:
                out_tentative.unlink()
                return None
            shift = 1200.0 * np.log2(target_f0 / fw)
            if abs(shift) > 0.5:
                x = resample_tune(x, sr, shift)
                steps.append(f"pitch-shift-{shift:+.1f}c")
            if derived:
                x = make_tremolo(x, sr, c.f0)
                steps.append("two-reed-detune-24cents")
            x = normalize(x, sr)
            steps += ["fade-30ms", "normalize--3dBFS", f"pad/trim-{TARGET_LEN}s"]
            out_tentative = out_dir / f"{out_stem}.wav"
            write_wav(out_tentative, x, sr)
            # 自检——直接测写盘成品（与验收工具同一数据路径）
            xc, sr_chk = read_wav(str(out_tentative))
            frames_chk = yin_f0_track(xc, sr_chk)
            f0_chk, _ = steady_from_frames(frames_chk)
            if f0_chk <= 0:
                out_tentative.unlink()
                print(f"    .. {note} <- {Path(c.path).name} 自检失败(无基频)", flush=True)
                return None
            meas_name, check_cents = midi_to_name(hz_to_midi(f0_chk))
            tol = 25.0 if derived else 15.0
            segs_chk = segment_notes(frames_chk, sr_chk)
            span = sum(s["end"] - s["start"] for s in segs_chk) or 1.0
            good = sum(s["end"] - s["start"] for s in segs_chk
                       if abs(s["midi"] - midi_target) <= 0.3)
            mixed = bool(segs_chk) and (good / span) < 0.45
            if not (meas_name == note and abs(check_cents) <= tol and not mixed):
                out_tentative.unlink()
                print(f"    .. {note} <- {Path(c.path).name} 自检不通过"
                      f"(音名 {meas_name}/{note}, {check_cents:+.1f}c, 混音 {good / span:.0%})", flush=True)
                return None
            return check_cents, steps

        rendered = None
        only = setup.get("only_collections")
        for c in pick_ranked(cands, midi_target, setup["prefer"], only=only)[:5]:
            derived = set_name == "tremolo_C"
            r = produce(c, derived)
            if r:
                rendered = (c, derived, *r)
                break
        if rendered is None:
            # 变调回退：取离目标最近的候选，精确变调到目标音（保证无缺口，来源如实标注）
            pool_t = [c for c in cands if (only is None or c.collection in only)]
            near = min(pool_t, key=lambda cc: abs(cc.midi - midi_target))
            transpose_c = 1200.0 * np.log2(target_f0 / near.f0)
            if abs(transpose_c) <= 1300.0:
                print(f"  [transpose] {note} <- {Path(near.path).name} ({transpose_c:+.0f}c 变调)", flush=True)
                r = produce(near, derived=(set_name == "tremolo_C"), transpose_c=transpose_c)
                if r:
                    rendered = (near, True, *r)
        if rendered is None:
            manifest["missing"].append(note)
            print(f"  !! {note}: 无合格候选样本", flush=True)
            continue

        c, derived, check_cents, steps = rendered
        out_path = out_dir / f"{out_stem}.wav"
        entry = {
            "file": out_path.name, "note": note, "key": key, "midi": midi_target,
            "source": c.path, "collection": c.collection, "license": c.license,
            "provenance": c.provenance, "measured_f0": c.f0, "cents_error": c.cents,
            "verified_cents": round(check_cents, 1),
            "source_duration": c.duration, "source_note_len": c.note_len,
            "derived": derived, "processing": steps,
        }
        entry.update(extra)
        manifest["files"].append(entry)
        tag = "派生" if derived else "真实"
        print(f"  {note:<4s} <- {Path(c.path).name} ({tag}, 校后 {check_cents:+.1f}c)", flush=True)

    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", choices=list(SETUP), help="只构建指定集")
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args()

    cache = Path(__file__).parent / "candidates_cache.json"
    known: dict[str, dict] = {}
    if cache.exists():
        for d in json.loads(cache.read_text(encoding="utf-8")):
            known[d["path"]] = d
        print(f"缓存已有 {len(known)} 条，增量测量新素材 ...", flush=True)
    else:
        print("测量素材目录 ...", flush=True)
    cands: list[Candidate] = []
    new_ct = 0
    for f in sorted(SRC.rglob("*.wav")):
        sub = _collection_of(f)
        if sub is None:
            continue
        rec = known.get(str(f))
        if rec and rec.get("_cache_version") == CACHE_VERSION:
            cands.append(Candidate(**{k: v for k, v in rec.items() if k != "_cache_version"}))
            continue
        if sub == "thesoundfontmaker" and f.name.startswith("harmonica"):
            continue  # SF2 转出的整库文件/长录音
        c = measure(f, sub)
        new_ct += 1
        if c:
            cands.append(c)
        print(f"  measured {f.name}: {midi_to_name(c.midi)[0] if c else '-'}"
              f"{' [single]' if c and c.single else ''}", flush=True)
    if new_ct:
        cache.write_text(json.dumps(
            [{**asdict(c), "_cache_version": CACHE_VERSION} for c in cands],
            ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"共 {len(cands)} 个单音候选（新增 {new_ct}）", flush=True)

    sets = [args.set] if args.set else list(SETUP)
    for s in sets:
        print(f"\n== 构建 {s} ==", flush=True)
        build(s, cands, Path(args.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
